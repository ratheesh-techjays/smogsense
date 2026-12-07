"""Open-Meteo provider (keyless): geocoding, CAMS air-quality forecast and weather."""

import asyncio
from dataclasses import replace

import httpx

from smogsense.models import HourlyPoint, Location
from smogsense.providers.base import ProviderError, RawConditions, TTLCache

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
RETRY_STATUS = {429, 500, 502, 503, 504}


class OpenMeteoProvider:
    name = "Open-Meteo (CAMS)"

    def __init__(
        self, client: httpx.AsyncClient, cache: TTLCache, retries: int = 2, backoff: float = 0.4
    ) -> None:
        self.client = client
        self.cache = cache
        self.retries = retries
        self.backoff = backoff

    async def _get(self, url: str, params: dict) -> dict:
        """GET with retries on timeouts, connection errors, 429 and 5xx (exponential backoff)."""
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                resp = await self.client.get(url, params=params)
                if resp.status_code in RETRY_STATUS and attempt < self.retries:
                    last = httpx.HTTPStatusError("retryable", request=resp.request, response=resp)
                else:
                    resp.raise_for_status()
                    return resp.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last = exc
            except (httpx.HTTPError, ValueError) as exc:
                raise ProviderError(f"Open-Meteo request failed: {exc.__class__.__name__}") from exc
            if attempt < self.retries:
                await asyncio.sleep(self.backoff * 2**attempt)
        raise ProviderError(f"Open-Meteo unavailable: {last.__class__.__name__}") from last

    async def geocode(self, query: str, limit: int = 5) -> list[Location]:
        async def fetch() -> list[Location]:
            data = await self._get(
                GEOCODE_URL, {"name": query, "count": limit, "language": "en", "format": "json"}
            )
            return [
                Location(
                    name=r["name"],
                    latitude=r["latitude"],
                    longitude=r["longitude"],
                    country=r.get("country"),
                    admin=r.get("admin1"),
                )
                for r in data.get("results", [])
            ]

        return await self.cache.get_or_set(f"geo:{query.lower()}:{limit}", fetch)

    async def conditions(self, latitude: float, longitude: float) -> RawConditions:
        lat, lon = round(latitude, 2), round(longitude, 2)  # ~1 km: improves cache hit rate

        async def fetch() -> RawConditions:
            common = {"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 2}
            air, weather = await asyncio.gather(
                self._get(
                    AIR_URL,
                    common
                    | {
                        "current": "pm2_5,pm10,nitrogen_dioxide",
                        "hourly": "pm2_5,pm10,nitrogen_dioxide",
                    },
                ),
                self._get(
                    WEATHER_URL,
                    common
                    | {
                        "current": "temperature_2m,wind_speed_10m",
                        "hourly": "temperature_2m,wind_speed_10m",
                    },
                ),
            )
            return parse_open_meteo(air, weather)

        return await self.cache.get_or_set(
            f"cond:{lat}:{lon}", fetch, on_stale=lambda r: replace(r, stale=True)
        )


def parse_open_meteo(air: dict, weather: dict, hours: int = 24) -> RawConditions:
    """Merge air-quality and weather payloads into the next `hours` hourly points."""
    try:
        cur = air["current"]
        now_key = cur["time"][:13]  # 'YYYY-MM-DDTHH'
        a_hourly = air["hourly"]
        w_hourly = weather.get("hourly", {})
        w_index = {t[:13]: i for i, t in enumerate(w_hourly.get("time", []))}
        times: list[str] = a_hourly["time"]
        start = next((i for i, t in enumerate(times) if t[:13] == now_key), 0)

        points: list[HourlyPoint] = []
        for i in range(start, min(start + hours, len(times))):
            pm25 = a_hourly["pm2_5"][i]
            if pm25 is None:
                continue
            wi = w_index.get(times[i][:13])
            points.append(
                HourlyPoint(
                    time=times[i],
                    hour=int(times[i][11:13]),
                    pm25=float(pm25),
                    pm10=_at(a_hourly.get("pm10"), i),
                    no2=_at(a_hourly.get("nitrogen_dioxide"), i),
                    temperature_c=_at(w_hourly.get("temperature_2m"), wi),
                    wind_kmh=_at(w_hourly.get("wind_speed_10m"), wi),
                )
            )
        if cur.get("pm2_5") is None or not points:
            raise ProviderError("Open-Meteo returned no PM2.5 data for this location")

        w_cur = weather.get("current", {})
        return RawConditions(
            observed_at=cur["time"],
            current_pm25=float(cur["pm2_5"]),
            current_pm10=cur.get("pm10"),
            current_no2=cur.get("nitrogen_dioxide"),
            temperature_c=w_cur.get("temperature_2m"),
            wind_kmh=w_cur.get("wind_speed_10m"),
            hourly=points,
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderError("Unexpected Open-Meteo payload") from exc


def _at(values: list | None, index: int | None) -> float | None:
    if values is None or index is None or index >= len(values) or values[index] is None:
        return None
    return float(values[index])
