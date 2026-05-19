"""In-memory TTL cache — no persistent storage."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class _Entry(Generic[T]):
    value: T
    expires_at: float


class TTLCache(Generic[T]):
    """Simple bounded RAM cache with TTL eviction."""

    def __init__(self, max_entries: int, ttl_sec: int) -> None:
        self._max = max_entries
        self._ttl = ttl_sec
        self._data: dict[str, _Entry[T]] = {}

    def get(self, key: str) -> T | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        if time.time() > entry.expires_at:
            del self._data[key]
            return None
        return entry.value

    def set(self, key: str, value: T) -> None:
        if len(self._data) >= self._max:
            self._evict_oldest()
        self._data[key] = _Entry(value=value, expires_at=time.time() + self._ttl)

    def _evict_oldest(self) -> None:
        if not self._data:
            return
        oldest_key = min(self._data, key=lambda k: self._data[k].expires_at)
        del self._data[oldest_key]

    def clear(self) -> None:
        self._data.clear()

    def size(self) -> int:
        now = time.time()
        expired = [k for k, v in self._data.items() if now > v.expires_at]
        for k in expired:
            del self._data[k]
        return len(self._data)
