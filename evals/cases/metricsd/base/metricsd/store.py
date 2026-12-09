"""The in-memory series store.

Every series is a list of ``(timestamp, value)`` points kept sorted by timestamp. Appending a point
with a timestamp the series already has replaces that point's value (the last write wins).

The store is shared by the ingest path, the scheduler jobs and the query engine, so every public
method holds ``self._lock`` for its whole duration. Callers that need a read-modify-write on one
series must use the methods here (``append``, ``extend``, ``delete_before``) instead of reading
with ``range`` and writing back.

Ownership: the store never hands out its internal lists. :meth:`SeriesStore.range` and
:meth:`SeriesStore.dump` return fresh lists that the caller may keep, sort or modify
(CONTRIBUTING.md, "Ownership of point lists").
"""

from __future__ import annotations

import bisect
import math
import threading
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .labels import Matcher, matches_all
from .model import Point, SeriesKey, key_labels

_LOW = -math.inf


class SeriesStore:
    """Thread-safe map of series key to sorted points."""

    def __init__(self) -> None:
        self._series: Dict[SeriesKey, List[Point]] = {}
        self._lock = threading.RLock()

    # --- writes -------------------------------------------------------------------------------

    def append(self, key: SeriesKey, ts: float, value: float) -> None:
        """Add one point; a point with the same timestamp is replaced."""
        with self._lock:
            points = self._series.setdefault(key, [])
            if not points or ts > points[-1][0]:
                points.append((ts, value))
                return
            index = bisect.bisect_left(points, (ts, _LOW))
            if index < len(points) and points[index][0] == ts:
                points[index] = (ts, value)
            else:
                points.insert(index, (ts, value))

    def extend(self, key: SeriesKey, points: Iterable[Point]) -> int:
        """Add many points; returns how many were given."""
        count = 0
        with self._lock:
            for ts, value in points:
                self.append(key, ts, value)
                count += 1
        return count

    def delete_before(self, cutoff: float) -> int:
        """Remove every point strictly older than ``cutoff``; series left empty are dropped.

        Returns the number of points removed.
        """
        removed = 0
        with self._lock:
            for key in list(self._series):
                points = self._series[key]
                index = bisect.bisect_left(points, (cutoff, _LOW))
                if index:
                    del points[:index]
                    removed += index
                if not points:
                    del self._series[key]
        return removed

    def count_before(self, cutoff: float) -> int:
        """How many points :meth:`delete_before` would remove."""
        with self._lock:
            return sum(bisect.bisect_left(p, (cutoff, _LOW)) for p in self._series.values())

    def drop(self, key: SeriesKey) -> bool:
        with self._lock:
            return self._series.pop(key, None) is not None

    # --- reads --------------------------------------------------------------------------------

    def range(self, key: SeriesKey, start: Optional[float] = None, end: Optional[float] = None) -> List[Point]:
        """The points of ``key`` with ``start <= ts < end`` (either bound may be None), oldest first.

        Returns a new list; an unknown key gives an empty list.
        """
        with self._lock:
            points = self._series.get(key)
            if not points:
                return []
            lo = 0 if start is None else bisect.bisect_left(points, (start, _LOW))
            hi = len(points) if end is None else bisect.bisect_left(points, (end, _LOW))
            return points[lo:hi]

    def latest(self, key: SeriesKey) -> Optional[Point]:
        with self._lock:
            points = self._series.get(key)
            return points[-1] if points else None

    def first(self, key: SeriesKey) -> Optional[Point]:
        with self._lock:
            points = self._series.get(key)
            return points[0] if points else None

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
            return [(key, list(self._series[key])) for key in sorted(self._series)]

    def point_count(self) -> int:
        with self._lock:
            return sum(len(p) for p in self._series.values())

    def __len__(self) -> int:
        with self._lock:
            return len(self._series)

    def __contains__(self, key: object) -> bool:
        with self._lock:
            return key in self._series
