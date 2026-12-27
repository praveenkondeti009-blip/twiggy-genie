"""A tiny thread-safe in-process TTL cache.

The seeded catalog (restaurants/dishes) is static reference data, so catalog
list/search responses can be safely reused for a short window. This keeps
Browse responsive when the database is remote (each query pays a full network
round-trip) without changing any filtering or guardrail behaviour: the cache
key always includes the *effective* (post-guardrail) query parameters.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable
from typing import Any


class TTLCache:
    """A minimal TTL + LRU-ish cache guarded by a lock."""

    def __init__(self, ttl_seconds: float, max_entries: int = 512) -> None:
        self._ttl = max(ttl_seconds, 0.0)
        self._max = max(max_entries, 1)
        self._lock = threading.Lock()
        self._store: dict[Hashable, tuple[float, Any]] = {}

    def get(self, key: Hashable) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at < now:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: Hashable, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self._max:
                for stale in [k for k, (exp, _) in self._store.items() if exp < now]:
                    self._store.pop(stale, None)
                if len(self._store) >= self._max:
                    self._store.pop(next(iter(self._store)), None)
            self._store[key] = (now + self._ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


def cached_call(cache: TTLCache, key: Hashable, producer: Callable[[], Any]) -> Any:
    """Return the cached value for ``key`` or compute, store and return it."""
    value = cache.get(key)
    if value is not None:
        return value
    value = producer()
    cache.set(key, value)
    return value
