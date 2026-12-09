"""Rollups: per-bucket statistics of a series.

A rollup row summarises the points of one series that fall into one bucket (see buckets.py):
count, sum, min, max and the last value. A row carries both ends of its bucket, ``start``
(inclusive) and ``end`` (exclusive), in milliseconds; its width is ``end - start``.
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
    start: int
    end: int
    count: int
    total: float
    minimum: float
    maximum: float
    last: float

    @property
    def width(self) -> int:
        return self.end - self.start

    @property
    def ts(self) -> int:
        """The last millisecond the row covers: from then on its values no longer change."""
        return self.end - 1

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


def compute_rollup(points: Sequence[Point], width_ms: int) -> List[RollupRow]:
    """One row per bucket that has at least one point, oldest first."""
    rows = []
    for start, values in split_into_buckets(points, width_ms):
        rows.append(
            RollupRow(
                start=start,
                end=start + width_ms,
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
    width_ms: int,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None,
) -> List[RollupRow]:
    """Rows of one series between ``start_ms`` and ``end_ms``; the start is moved back to a bucket
    boundary so that the first row is complete."""
    if start_ms is not None:
        start_ms = bucket_start(start_ms, width_ms)
    return compute_rollup(store.range(key, start_ms, end_ms), width_ms)


class RollupStore:
    """Rows per (series, width), keyed by bucket start. Thread-safe."""

    def __init__(self) -> None:
        self._rows: Dict[Tuple[SeriesKey, int], Dict[int, RollupRow]] = {}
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
        self, key: SeriesKey, width_ms: int, start_ms: Optional[int] = None, end_ms: Optional[int] = None
    ) -> List[RollupRow]:
        with self._lock:
            table = self._rows.get((key, width_ms), {})
            found = [
                row
                for row in table.values()
                if (start_ms is None or row.start >= start_ms) and (end_ms is None or row.start < end_ms)
            ]
        return sorted(found)

    def keys(self, width_ms: Optional[int] = None) -> List[SeriesKey]:
        with self._lock:
            found = {key for key, w in self._rows if width_ms is None or w == width_ms}
        return sorted(found)

    def widths(self) -> List[int]:
        with self._lock:
            return sorted({w for _, w in self._rows})

    def delete_before(self, cutoff: int) -> int:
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
    widths_ms: Sequence[int],
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None,
) -> int:
    """Recompute the rows of every series and width between ``start_ms`` and ``end_ms``; returns the
    number of rows written."""
    written = 0
    for key in store.keys():
        for width in widths_ms:
            written += rollups.update(key, rollup_series(store, key, width, start_ms, end_ms))
    return written
