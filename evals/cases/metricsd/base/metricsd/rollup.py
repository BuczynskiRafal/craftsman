"""Rollups: per-bucket statistics of a series.

A rollup row summarises the points of one series that fall into one bucket (see buckets.py):
count, sum, min, max and the last value. Rows are stamped with the start of their bucket.
The :class:`RollupStore` keeps the rows the daemon computes, per series and width.
"""

from __future__ import annotations

import threading
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from .buckets import bucket_start, split_into_buckets
from .model import Point, SeriesKey
from .store import SeriesStore

STATS = ("avg", "sum", "min", "max", "count", "last")


class RollupRow(NamedTuple):
    start: float
    width: float
    count: int
    total: float
    minimum: float
    maximum: float
    last: float

    @property
    def avg(self) -> float:
        return self.total / self.count

    def stat(self, name: str) -> float:
        if name == "avg":
            return self.avg
        if name == "sum":
            return self.total
        if name == "min":
            return self.minimum
        if name == "max":
            return self.maximum
        if name == "count":
            return float(self.count)
        if name == "last":
            return self.last
        raise ValueError(f"unknown rollup statistic {name!r}")


def compute_rollup(points: Iterable[Point], width: float) -> List[RollupRow]:
    """One row per bucket that has at least one point, oldest first."""
    rows = []
    for start, values in split_into_buckets(points, width):
        rows.append(
            RollupRow(
                start=start,
                width=width,
                count=len(values),
                total=float(sum(values)),
                minimum=float(min(values)),
                maximum=float(max(values)),
                last=float(values[-1]),
            )
        )
    return rows


def rollup_series(
    store: SeriesStore,
    key: SeriesKey,
    width: float,
    start: Optional[float] = None,
    end: Optional[float] = None,
) -> List[RollupRow]:
    """Rows of one series between ``start`` and ``end``; ``start`` is moved back to a bucket boundary
    so that the first row is complete."""
    if start is not None:
        start = bucket_start(start, width)
    return compute_rollup(store.range(key, start, end), width)


class RollupStore:
    """Rows per (series, width), keyed by bucket start. Thread-safe."""

    def __init__(self) -> None:
        self._rows: Dict[Tuple[SeriesKey, float], Dict[float, RollupRow]] = {}
        self._lock = threading.Lock()

    def update(self, key: SeriesKey, rows: Iterable[RollupRow]) -> int:
        """Insert or replace rows (a row replaces the row with the same width and start)."""
        count = 0
        with self._lock:
            for row in rows:
                self._rows.setdefault((key, row.width), {})[row.start] = row
                count += 1
        return count

    def rows(
        self, key: SeriesKey, width: float, start: Optional[float] = None, end: Optional[float] = None
    ) -> List[RollupRow]:
        with self._lock:
            table = self._rows.get((key, width), {})
            found = [
                row
                for row in table.values()
                if (start is None or row.start >= start) and (end is None or row.start < end)
            ]
        return sorted(found)

    def keys(self, width: Optional[float] = None) -> List[SeriesKey]:
        with self._lock:
            found = {key for key, w in self._rows if width is None or w == width}
        return sorted(found)

    def widths(self) -> List[float]:
        with self._lock:
            return sorted({w for _, w in self._rows})

    def delete_before(self, cutoff: float) -> int:
        """Remove rows whose bucket starts before ``cutoff``."""
        removed = 0
        with self._lock:
            for table_key in list(self._rows):
                table = self._rows[table_key]
                for start in [s for s in table if s < cutoff]:
                    del table[start]
                    removed += 1
                if not table:
                    del self._rows[table_key]
        return removed

    def row_count(self) -> int:
        with self._lock:
            return sum(len(t) for t in self._rows.values())


def run_rollups(
    store: SeriesStore,
    rollups: RollupStore,
    widths: Sequence[float],
    start: Optional[float] = None,
    end: Optional[float] = None,
) -> int:
    """Recompute the rows of every series and width between ``start`` and ``end``; returns the
    number of rows written."""
    written = 0
    for key in store.keys():
        for width in widths:
            written += rollups.update(key, rollup_series(store, key, width, start, end))
    return written
