"""The in-memory series store.

Every series is a list of ``(timestamp, value)`` points kept sorted by timestamp. Appending a point
with a timestamp the series already has replaces that point's value (the last write wins).

The store is shared by the ingest path, the scheduler jobs and the query engine, so every public
method holds ``self._lock`` for its whole duration. Callers that need a read-modify-write on one
series must use the methods here (``append``, ``extend``, ``delete_before``, ``rewrite_before``)
instead of reading with ``range`` and writing back.

Ownership: the store never hands out its internal lists. :meth:`SeriesStore.range` and
:meth:`SeriesStore.dump` return fresh lists that the caller may keep, sort or modify
(CONTRIBUTING.md, "Ownership of point lists").
"""

from __future__ import annotations

import bisect
import threading
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .labels import Matcher, matches_all
from .model import Point, SeriesKey, key_labels

Rewrite = Callable[[List[Point]], List[Point]]


class _Series:
    """The points of one series plus their timestamps as a separate list, for bisection."""

    __slots__ = ("ts", "points")

    def __init__(self) -> None:
        self.ts: List[int] = []
        self.points: List[Point] = []

    def __len__(self) -> int:
        return len(self.ts)


class SeriesStore:
    """Thread-safe map of series key to sorted points."""

    def __init__(self) -> None:
        self._series: Dict[SeriesKey, _Series] = {}
        self._lock = threading.RLock()

    # --- writes -------------------------------------------------------------------------------

    def append(self, key: SeriesKey, ts: int, value: float) -> None:
        """Add one point; a point with the same timestamp is replaced."""
        with self._lock:
            series = self._series.get(key)
            if series is None:
                series = self._series[key] = _Series()
            if not series.ts or ts > series.ts[-1]:
                series.ts.append(ts)
                series.points.append((ts, value))
                return
            index = bisect.bisect_left(series.ts, ts)
            if index < len(series.ts) and series.ts[index] == ts:
                series.points[index] = (ts, value)
            else:
                series.ts.insert(index, ts)
                series.points.insert(index, (ts, value))

    def extend(self, key: SeriesKey, points: Iterable[Point]) -> int:
        """Add many points; returns how many were given."""
        count = 0
        with self._lock:
            for ts, value in points:
                self.append(key, ts, value)
                count += 1
        return count

    def delete_before(self, cutoff: int) -> int:
        """Remove every point strictly older than ``cutoff``; series left empty are dropped.

        Returns the number of points removed.
        """
        removed = 0
        with self._lock:
            for key in list(self._series):
                series = self._series[key]
                index = bisect.bisect_left(series.ts, cutoff)
                if index:
                    del series.ts[:index]
                    del series.points[:index]
                    removed += index
                if not series:
                    del self._series[key]
        return removed

    def count_before(self, cutoff: int) -> int:
        """How many points :meth:`delete_before` would remove."""
        with self._lock:
            return sum(bisect.bisect_left(s.ts, cutoff) for s in self._series.values())

    def rewrite_before(self, key: SeriesKey, end: int, rewrite: Rewrite) -> Tuple[int, int]:
        """Replace the points of ``key`` older than ``end`` by ``rewrite(points)``, atomically.

        ``rewrite`` gets a copy of the points, oldest first, and returns the replacement points,
        which must all be older than ``end``. Returns (points before, points after).
        """
        with self._lock:
            series = self._series.get(key)
            if series is None:
                return 0, 0
            hi = bisect.bisect_left(series.ts, end)
            if hi == 0:
                return 0, 0
            replacement = sorted(rewrite(series.points[:hi]))
            if replacement and replacement[-1][0] >= end:
                raise ValueError("rewritten points must stay before the end of the range")
            series.points[:hi] = replacement
            series.ts[:hi] = [ts for ts, _ in replacement]
            if not series:
                del self._series[key]
            return hi, len(replacement)

    def drop(self, key: SeriesKey) -> bool:
        with self._lock:
            return self._series.pop(key, None) is not None

    # --- reads --------------------------------------------------------------------------------

    def range(self, key: SeriesKey, start: Optional[int] = None, end: Optional[int] = None) -> List[Point]:
        """The points of ``key`` with ``start <= ts < end`` (either bound may be None), oldest first.

        An unknown key gives an empty list.
        """
        with self._lock:
            series = self._series.get(key)
            if not series:
                return []
            lo = 0 if start is None else bisect.bisect_left(series.ts, start)
            hi = len(series) if end is None else bisect.bisect_left(series.ts, end)
            if lo == 0 and hi == len(series):
                return series.points
            return series.points[lo:hi]

    def latest(self, key: SeriesKey) -> Optional[Point]:
        with self._lock:
            series = self._series.get(key)
            return series.points[-1] if series else None

    def first(self, key: SeriesKey) -> Optional[Point]:
        with self._lock:
            series = self._series.get(key)
            return series.points[0] if series else None

    def keys(self, name: Optional[str] = None, matchers: Sequence[Matcher] = ()) -> List[SeriesKey]:
        """Keys of the series with metric ``name`` (any name if None) matching every matcher, sorted."""
        with self._lock:
            found = [
                key
                for key in self._series
                if (name is None or key[0] == name) and matches_all(matchers, key_labels(key))
            ]
        return sorted(found)

    def names(self) -> List[str]:
        with self._lock:
            return sorted({key[0] for key in self._series})

    def dump(self) -> List[Tuple[SeriesKey, List[Point]]]:
        """Every series with a copy of its points, sorted by key."""
        with self._lock:
            return [(key, list(self._series[key].points)) for key in sorted(self._series)]

    def point_count(self) -> int:
        with self._lock:
            return sum(len(s) for s in self._series.values())

    def __len__(self) -> int:
        with self._lock:
            return len(self._series)

    def __contains__(self, key: object) -> bool:
        with self._lock:
            return key in self._series
