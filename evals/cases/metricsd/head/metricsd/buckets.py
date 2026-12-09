"""Time buckets.

A bucket of width ``w`` (milliseconds) is the half-open interval ``[start, start + w)`` where
``start`` is a multiple of ``w`` counted from the Unix epoch. A point at exactly ``start + w``
belongs to the next bucket. Every module that groups points by time (rollups, downsampling, the
query engine) goes through these helpers so that they agree on the boundaries.
"""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence, Tuple

from .model import Point


def check_width(width_ms: int) -> None:
    if not width_ms > 0:
        raise ValueError(f"bucket width must be positive, not {width_ms!r}")


def bucket_start(ts_ms: int, width_ms: int) -> int:
    """Start of the bucket that contains ``ts_ms``."""
    check_width(width_ms)
    return ts_ms - ts_ms % width_ms


def bucket_end(ts_ms: int, width_ms: int) -> int:
    """End (exclusive) of the bucket that contains ``ts_ms``."""
    return bucket_start(ts_ms, width_ms) + width_ms


def bucket_starts(start_ms: int, end_ms: int, width_ms: int) -> List[int]:
    """Starts of every bucket that overlaps ``[start_ms, end_ms)``, in order."""
    check_width(width_ms)
    if end_ms <= start_ms:
        return []
    first = bucket_start(start_ms, width_ms)
    return list(range(first, end_ms, width_ms))


def split_into_buckets(points: Iterable[Point], width_ms: int) -> List[Tuple[int, List[float]]]:
    """Group points into ``(bucket start, [values...])`` pairs, oldest first.

    Points must be sorted by timestamp, as ``SeriesStore.range`` returns them, so that one pass is
    enough; the values inside a bucket keep the order of the points.
    """
    check_width(width_ms)
    groups: List[Tuple[int, List[float]]] = []
    end: Optional[int] = None
    values: List[float] = []
    for ts, value in points:
        if end is None or ts > end:
            start = bucket_start(ts, width_ms)
            end = start + width_ms
            values = []
            groups.append((start, values))
        values.append(value)
    return groups


def covering_range(start_ms: int, end_ms: int, widths_ms: Sequence[int]) -> Tuple[int, int]:
    """Widen ``[start_ms, end_ms)`` so that it starts and ends on a boundary of every width."""
    lo, hi = start_ms, end_ms
    for width in widths_ms:
        lo = min(lo, bucket_start(lo, width))
        if bucket_start(hi, width) != hi:
            hi = max(hi, bucket_end(hi, width))
    return lo, hi
