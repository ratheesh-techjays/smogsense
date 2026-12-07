import httpx
import pytest
import respx

from smogsense.providers.base import ProviderError, TTLCache
from smogsense.providers.open_meteo import AIR_URL, WEATHER_URL, OpenMeteoProvider, parse_open_meteo

TIMES = [f"2026-12-07T{h:02d}:00" for h in range(24)] + [
    f"2026-12-08T{h:02d}:00" for h in range(24)
]
AIR = {
    "current": {"time": "2026-12-07T15:00", "pm2_5": 120.5, "pm10": 200, "nitrogen_dioxide": 40},
    "hourly": {
        "time": TIMES,
        "pm2_5": [float(i) for i in range(48)],
        "pm10": [None] * 48,
        "nitrogen_dioxide": [1.0] * 48,
    },
}
WEATHER = {
    "current": {"temperature_2m": 14.2, "wind_speed_10m": 3.1},
    "hourly": {"time": TIMES, "temperature_2m": [10.0] * 48, "wind_speed_10m": [2.0] * 48},
}


def test_parse_starts_at_current_hour_and_takes_24():
    raw = parse_open_meteo(AIR, WEATHER)
    assert raw.current_pm25 == 120.5
    assert len(raw.hourly) == 24
    assert raw.hourly[0].hour == 15 and raw.hourly[0].pm25 == 15.0
    assert raw.hourly[-1].hour == 14
    assert raw.hourly[0].pm10 is None and raw.hourly[0].wind_kmh == 2.0


def test_parse_rejects_missing_pm():
    bad = {**AIR, "current": {**AIR["current"], "pm2_5": None}}
    with pytest.raises(ProviderError):
        parse_open_meteo(bad, WEATHER)


def test_parse_rejects_garbage():
    with pytest.raises(ProviderError):
        parse_open_meteo({"nope": 1}, {})


@respx.mock
async def test_conditions_are_cached():
    air_route = respx.get(AIR_URL).mock(return_value=httpx.Response(200, json=AIR))
    respx.get(WEATHER_URL).mock(return_value=httpx.Response(200, json=WEATHER))
    async with httpx.AsyncClient() as client:
        provider = OpenMeteoProvider(client, TTLCache(60))
        a = await provider.conditions(28.611, 77.209)
        b = await provider.conditions(28.612, 77.208)  # rounds to the same ~1 km cell
    assert a is b
    assert air_route.call_count == 1


@respx.mock
async def test_upstream_error_becomes_provider_error():
    respx.get(AIR_URL).mock(return_value=httpx.Response(503))
    respx.get(WEATHER_URL).mock(return_value=httpx.Response(200, json=WEATHER))
    async with httpx.AsyncClient() as client:
        with pytest.raises(ProviderError):
            await OpenMeteoProvider(client, TTLCache(60)).conditions(1, 1)


@respx.mock
async def test_retries_transient_errors():
    air_route = respx.get(AIR_URL).mock(
        side_effect=[httpx.Response(503), httpx.ConnectTimeout("t"), httpx.Response(200, json=AIR)]
    )
    respx.get(WEATHER_URL).mock(return_value=httpx.Response(200, json=WEATHER))
    async with httpx.AsyncClient() as client:
        provider = OpenMeteoProvider(client, TTLCache(60), retries=2, backoff=0)
        raw = await provider.conditions(10, 10)
    assert air_route.call_count == 3 and raw.current_pm25 == 120.5


@respx.mock
async def test_serves_stale_data_when_upstream_goes_down():
    air_route = respx.get(AIR_URL).mock(return_value=httpx.Response(200, json=AIR))
    respx.get(WEATHER_URL).mock(return_value=httpx.Response(200, json=WEATHER))
    async with httpx.AsyncClient() as client:
        cache = TTLCache(ttl_seconds=0)  # everything expires immediately
        provider = OpenMeteoProvider(client, cache, retries=0, backoff=0)
        fresh = await provider.conditions(5, 5)
        air_route.mock(return_value=httpx.Response(500))
        stale = await provider.conditions(5, 5)
    assert not fresh.stale
    assert stale.stale and stale.current_pm25 == fresh.current_pm25


def test_cache_evicts_least_recently_used():
    cache = TTLCache(60, max_items=2)

    async def run():
        async def v(x):
            return x

        await cache.get_or_set("a", lambda: v(1))
        await cache.get_or_set("b", lambda: v(2))
        await cache.get_or_set("a", lambda: v(9))  # touch a
        await cache.get_or_set("c", lambda: v(3))  # evicts b
        a = await cache.get_or_set("a", lambda: v(9))  # still cached
        b = await cache.get_or_set("b", lambda: v(22))  # was evicted -> recomputed
        return a, b

    import asyncio

    assert asyncio.run(run()) == (1, 22)


# ---------------------------------------------------------------- reverse geocoding

from smogsense.providers.reverse import NOMINATIM_URL, ReverseGeocoder, parse_nominatim  # noqa: E402


def test_parse_nominatim_prefers_city_then_town():
    loc = parse_nominatim(
        {"address": {"town": "Kottayam", "state": "Kerala", "country": "India"}}, 9.59, 76.52
    )
    assert (loc.name, loc.admin, loc.country) == ("Kottayam", "Kerala", "India")
    loc = parse_nominatim({"address": {"city": "Chennai", "county": "X"}}, 13.08, 80.27)
    assert loc.name == "Chennai"


def test_parse_nominatim_rejects_empty():
    with pytest.raises(ProviderError):
        parse_nominatim({"address": {}}, 0, 0)


@respx.mock
async def test_reverse_lookup_rounds_coordinates_and_caches():
    route = respx.get(NOMINATIM_URL).mock(
        return_value=httpx.Response(200, json={"address": {"city": "Pune", "country": "India"}})
    )
    async with httpx.AsyncClient() as client:
        geo = ReverseGeocoder(client, TTLCache(60), min_interval=0)
        a = await geo.lookup(18.52043, 73.85674)
        b = await geo.lookup(18.5199, 73.8601)  # same ~1 km cell
    assert a.name == b.name == "Pune"
    assert route.call_count == 1
    sent = route.calls[0].request.url.params
    assert sent["lat"] == "18.52" and sent["zoom"] == "10"  # city-level, rounded
    assert "SmogSense" in route.calls[0].request.headers["user-agent"]
