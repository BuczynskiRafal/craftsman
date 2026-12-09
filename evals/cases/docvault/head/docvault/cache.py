"""In-process cache with a time-to-live.

Used for values that are read on every request and change rarely (permission levels, popular
tags). ``None`` cannot be cached: :meth:`TTLCache.get` returns ``None`` for a miss. Whoever
changes the data behind a cached value invalidates it in the same request; see CONTRIBUTING.md.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Callable


class TTLCache:
    def __init__(self, clock, ttl: float = 300.0, max_entries: int = 10_000) -> None:
        self.clock = clock
        self.ttl = ttl
        self.max_entries = max_entries
        self._data: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str):
        entry = self._data.get(key)
        if entry is None:
            self.misses += 1
            return None
        expires, value = entry
        if expires <= self.clock.now():
            del self._data[key]
            self.misses += 1
            return None
        self._data.move_to_end(key)
        self.hits += 1
        return value

    def set(self, key: str, value, ttl: float | None = None) -> None:
        if value is None:
            raise ValueError("None cannot be cached")
        self._data[key] = (self.clock.now() + (self.ttl if ttl is None else ttl), value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)

    def get_or_set(self, key: str, compute: Callable[[], object], ttl: float | None = None):
        value = self.get(key)
        if value is None:
            value = compute()
            self.set(key, value, ttl)
        return value

    def invalidate(self, key: str) -> bool:
        return self._data.pop(key, None) is not None

    def invalidate_prefix(self, prefix: str) -> int:
        return self.invalidate_where(lambda key: key.startswith(prefix))

    def invalidate_where(self, predicate: Callable[[str], bool]) -> int:
        doomed = [key for key in self._data if predicate(key)]
        for key in doomed:
            del self._data[key]
        return len(doomed)

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)

    def stats(self) -> dict:
        return {"entries": len(self._data), "hits": self.hits, "misses": self.misses}
