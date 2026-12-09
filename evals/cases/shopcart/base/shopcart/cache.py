"""In-process caches with a time to live.

Use :func:`make_key` for every key: a key must contain *every* input the cached value depends
on (tier, account, category, version, ...). A cache that can hold data of one account must be
reached through :meth:`AccountCache.scope`, so that clearing an account's data is one call.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Callable, Hashable

from shopcart.clock import Clock

_MISSING = object()


def make_key(*parts: Hashable) -> tuple:
    """A cache key; ``None`` parts become ``"*"`` so that "all categories" has a stable key."""
    return tuple("*" if part is None else part for part in parts)


class TTLCache:
    def __init__(self, clock: Clock, ttl_seconds: float = 60, max_entries: int = 1024) -> None:
        self.clock = clock
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def _now(self) -> float:
        return self.clock.now().timestamp()

    def get(self, key: tuple, default: Any = None) -> Any:
        entry = self._entries.get(key)
        if entry is None or entry[0] <= self._now():
            if entry is not None:
                del self._entries[key]
            self.misses += 1
            return default
        self.hits += 1
        self._entries.move_to_end(key)
        return entry[1]

    def set(self, key: tuple, value: Any) -> None:
        self._entries[key] = (self._now() + self.ttl_seconds, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    def get_or_compute(self, key: tuple, compute: Callable[[], Any]) -> Any:
        value = self.get(key, _MISSING)
        if value is _MISSING:
            value = compute()
            self.set(key, value)
        return value

    def invalidate(self, key: tuple) -> None:
        self._entries.pop(key, None)

    def invalidate_prefix(self, prefix: tuple) -> int:
        doomed = [key for key in self._entries if key[: len(prefix)] == prefix]
        for key in doomed:
            del self._entries[key]
        return len(doomed)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)


class AccountCache:
    """A TTLCache partitioned by account."""

    def __init__(self, cache: TTLCache) -> None:
        self.cache = cache

    def scope(self, owner: str) -> _Scope:
        return _Scope(self.cache, owner)


class _Scope:
    def __init__(self, cache: TTLCache, owner: str) -> None:
        self._cache = cache
        self._owner = owner

    def get_or_compute(self, key: tuple, compute: Callable[[], Any]) -> Any:
        return self._cache.get_or_compute(("account", self._owner, *key), compute)

    def clear(self) -> int:
        return self._cache.invalidate_prefix(("account", self._owner))
