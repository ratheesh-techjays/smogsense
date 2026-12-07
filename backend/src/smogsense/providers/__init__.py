"""Air-data providers. Open-Meteo works without a key; Google Maps Platform plugs in later."""

from functools import lru_cache

import httpx

from smogsense.config import get_settings
from smogsense.providers.base import AirDataProvider, ProviderError, RawConditions, TTLCache
from smogsense.providers.open_meteo import OpenMeteoProvider
from smogsense.providers.reverse import ReverseGeocoder

__all__ = [
    "AirDataProvider",
    "ProviderError",
    "RawConditions",
    "ReverseGeocoder",
    "get_provider",
    "get_reverse_geocoder",
]


@lru_cache
def get_provider() -> AirDataProvider:
    settings = get_settings()
    client = httpx.AsyncClient(
        timeout=settings.http_timeout_seconds,
        headers={"User-Agent": "smogsense/0.1"},
    )
    cache = TTLCache(settings.cache_ttl_seconds)
    # TODO(gcp): return GoogleAirQualityProvider when settings.google_maps_api_key is set.
    return OpenMeteoProvider(client, cache)


@lru_cache
def get_reverse_geocoder() -> ReverseGeocoder:
    settings = get_settings()
    client = httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    return ReverseGeocoder(client, TTLCache(ttl_seconds=7 * 24 * 3600))
