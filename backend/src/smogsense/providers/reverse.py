"""Reverse geocoding (coordinates -> city name) via OpenStreetMap Nominatim.

Privacy and fair use:
* Coordinates are rounded to 2 decimals (~1 km) before leaving the server.
* We ask for city-level detail only (zoom=10), never a street address.
* Results are cached, and requests are throttled to Nominatim's 1 request/second policy.
"""

import asyncio
import time

import httpx

from smogsense.models import Location
from smogsense.providers.base import ProviderError, TTLCache

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
# Nominatim's usage policy requires an identifying User-Agent.
USER_AGENT = "SmogSense/0.1 (air-quality assistant; low-volume city lookup)"
_PLACE_KEYS = ("city", "town", "village", "municipality", "suburb", "county", "state_district")


def parse_nominatim(data: dict, lat: float, lon: float) -> Location:
    address = data.get("address") or {}
    name = next((address[k] for k in _PLACE_KEYS if address.get(k)), None) or data.get("name")
    if not name:
        raise ProviderError("No place found at these coordinates")
    return Location(
        name=str(name)[:120],
        latitude=lat,
        longitude=lon,
        country=(address.get("country") or None),
        admin=(address.get("state") or address.get("region") or None),
    )


class ReverseGeocoder:
    def __init__(self, client: httpx.AsyncClient, cache: TTLCache, min_interval: float = 1.0):
        self.client = client
        self.cache = cache
        self.min_interval = min_interval
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def lookup(self, latitude: float, longitude: float) -> Location:
        lat, lon = round(latitude, 2), round(longitude, 2)

        async def fetch() -> Location:
            async with self._lock:  # serialise + throttle upstream calls
                wait = self.min_interval - (time.monotonic() - self._last)
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    resp = await self.client.get(
                        NOMINATIM_URL,
                        params={
                            "lat": lat,
                            "lon": lon,
                            "format": "jsonv2",
                            "zoom": 10,
                            "addressdetails": 1,
                            "accept-language": "en",
                        },
                        headers={"User-Agent": USER_AGENT},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                except (httpx.HTTPError, ValueError) as exc:
                    raise ProviderError(
                        f"Reverse geocoding failed: {exc.__class__.__name__}"
                    ) from exc
                finally:
                    self._last = time.monotonic()
            if "error" in data:
                raise ProviderError("No place found at these coordinates")
            return parse_nominatim(data, lat, lon)

        return await self.cache.get_or_set(f"rev:{lat}:{lon}", fetch)
