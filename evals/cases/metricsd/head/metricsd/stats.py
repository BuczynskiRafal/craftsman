"""Order statistics over points.

The functions here take a list of ``(timestamp, value)`` points and sort it in place by value
instead of copying it: their callers pass the fresh list ``SeriesStore.range()`` returns, which
belongs to the caller (CONTRIBUTING.md, "Ownership of point lists"). Do not pass a list you still
need in time order.
"""

from __future__ import annotations

import math
from typing import List, Optional

from .errors import QueryError
from .model import Point


def _value(point: Point) -> float:
    return point[1]


def sort_by_value(points: List[Point]) -> List[Point]:
    points.sort(key=_value)
    return points


def quantile(points: List[Point], q: float) -> Optional[float]:
    """The ``q``-quantile (0 <= q <= 1) of the values, linearly interpolated; None when empty."""
    if not 0.0 <= q <= 1.0:
        raise QueryError(f"quantile must be between 0 and 1, not {q!r}")
    if not points:
        return None
    sort_by_value(points)
    rank = q * (len(points) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    low_value = points[lower][1]
    high_value = points[upper][1]
    return low_value + (high_value - low_value) * (rank - lower)


def median(points: List[Point]) -> Optional[float]:
    return quantile(points, 0.5)


def spread(points: List[Point]) -> Optional[float]:
    """Largest minus smallest value."""
    if not points:
        return None
    sort_by_value(points)
    return points[-1][1] - points[0][1]


def stddev(points: List[Point]) -> Optional[float]:
    """Population standard deviation of the values."""
    if not points:
        return None
    values = [v for _, v in points]
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
