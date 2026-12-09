"""Time buckets.

A bucket of width ``w`` is the half-open interval ``[start, start + w)`` where ``start`` is a
multiple of ``w`` counted from the Unix epoch. A point at exactly ``start + w`` belongs to the next
bucket. Every module that groups points by time (rollups, the query engine) goes through these
helpers so that they agree on the boundaries.
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Sequence, Tuple

from .model import Point


def check_width(width: float) -> None:
    if not width > 0:
        raise ValueError(f"bucket width must be positive, not {width!r}")


def bucket_start(ts: float, width: float) -> float:
    """Start of the bucket that contains ``ts``."""
    check_width(width)
    return math.floor(ts / width) * width


def bucket_end(ts: float, width: float) -> float:
    """End (exclusive) of the bucket that contains ``ts``."""
    return bucket_start(ts, width) + width


def bucket_starts(start: float, end: float, width: float) -> List[float]:
    """Starts of every bucket that overlaps ``[start, end)``, in order."""
    check_width(width)
    if end <= start:
        return []
    first = bucket_start(start, width)
    count = int(math.ceil((end - first) / width))
    return [first + i * width for i in range(count)]


def split_into_buckets(points: Iterable[Point], width: float) -> List[Tuple[float, List[float]]]:
    """Group points into ``(bucket start, [values...])`` pairs, in order of first appearance.

    Points are expected to be sorted by timestamp (as ``SeriesStore.range`` returns them); the
    values inside a bucket keep the order of the points.
    """
    check_width(width)
    groups: Dict[float, List[float]] = {}
    order: List[float] = []
    for ts, value in points:
        start = bucket_start(ts, width)
        if start not in groups:
            groups[start] = []
            order.append(start)
        groups[start].append(value)
    return [(start, groups[start]) for start in order]


def covering_range(start: float, end: float, widths: Sequence[float]) -> Tuple[float, float]:
    """Widen ``[start, end)`` so that it starts and ends on a boundary of every width."""
    lo, hi = start, end
    for width in widths:
        lo = min(lo, bucket_start(lo, width))
        if bucket_start(hi, width) != hi:
            hi = max(hi, bucket_end(hi, width))
    return lo, hi
