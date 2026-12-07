"""Provider interface plus a tiny async TTL cache to keep upstream calls cheap."""

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

from smogsense.models import HourlyPoint, Location

log = logging.getLogger(__name__)


@dataclass
class RawConditions:
    """Provider-neutral snapshot: current values + next 24 hours (local time)."""

    observed_at: str
    current_pm25: float
    current_pm10: float | None
    current_no2: float | None
    temperature_c: float | None
    wind_kmh: float | None
    hourly: list[HourlyPoint] = field(default_factory=list)
    stale: bool = False


class AirDataProvider(Protocol):
    name: str

    async def geocode(self, query: str, limit: int = 5) -> list[Location]: ...

    async def conditions(self, latitude: float, longitude: float) -> RawConditions: ...


class TTLCache:
    """In-process TTL cache.

    * Concurrent misses for the same key are coalesced into a single upstream call.
    * Expired entries are kept as a fallback: if a refresh fails with `ProviderError`,
      the last good value is returned (callers can mark it stale) for up to `stale_ttl`.
    * Bounded size with least-recently-used eviction.
    """

    def __init__(self, ttl_seconds: int, max_items: int = 512, stale_ttl: int = 6 * 3600):
        self.ttl = ttl_seconds
        self.stale_ttl = stale_ttl
        self.max_items = max_items
        self._data: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self._locks: dict[str, asyncio.Lock] = {}

    def _fresh(self, key: str) -> object | None:
        hit = self._data.get(key)
        if hit and hit[0] > time.monotonic():
            self._data.move_to_end(key)
            return hit[1]
        return None

    async def get_or_set[T](
        self,
        key: str,
        factory: Callable[[], Awaitable[T]],
        on_stale: Callable[[T], T] | None = None,
    ) -> T:
        if (value := self._fresh(key)) is not None:
            return value  # type: ignore[return-value]
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            if (value := self._fresh(key)) is not None:
                return value  # type: ignore[return-value]
            try:
                value = await factory()
            except ProviderError:
                old = self._data.get(key)
                if old and old[0] + self.stale_ttl > time.monotonic() and on_stale:
                    log.warning("upstream failed; serving stale data for %s", key)
                    return on_stale(old[1])  # type: ignore[arg-type]
                raise
            self._data[key] = (time.monotonic() + self.ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_items:
                evicted, _ = self._data.popitem(last=False)
                self._locks.pop(evicted, None)
            return value


class ProviderError(RuntimeError):
    """Upstream data could not be fetched or parsed."""
