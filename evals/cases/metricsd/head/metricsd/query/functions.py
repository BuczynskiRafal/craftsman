"""Range functions of the query language.

Each function takes the points of one series inside the query window, oldest first, plus the
numeric arguments of the call, and returns a float (or None when the window does not hold enough
points). Point timestamps are milliseconds; ``rate`` still answers per second. The point list is the caller's fresh copy from ``SeriesStore.range()``; functions may
reorder it (see stats.py).
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .. import stats
from ..errors import QueryError
from ..model import Point
from ..timeutil import MS_PER_SECOND

Function = Callable[..., Optional[float]]


def f_avg(points: List[Point]) -> Optional[float]:
    return sum(v for _, v in points) / len(points) if points else None


def f_sum(points: List[Point]) -> Optional[float]:
    return float(sum(v for _, v in points)) if points else None


def f_min(points: List[Point]) -> Optional[float]:
    return min(v for _, v in points) if points else None


def f_max(points: List[Point]) -> Optional[float]:
    return max(v for _, v in points) if points else None


def f_count(points: List[Point]) -> Optional[float]:
    return float(len(points))


def f_first(points: List[Point]) -> Optional[float]:
    return points[0][1] if points else None


def f_last(points: List[Point]) -> Optional[float]:
    return points[-1][1] if points else None


def f_delta(points: List[Point]) -> Optional[float]:
    """Last value minus first value (for gauges)."""
    if len(points) < 2:
        return None
    return points[-1][1] - points[0][1]


def f_increase(points: List[Point]) -> Optional[float]:
    """Increase of a counter over the window; a drop is a counter reset and counts from zero."""
    if len(points) < 2:
        return None
    total = 0.0
    previous = points[0][1]
    for _, value in points[1:]:
        total += value - previous if value >= previous else value
        previous = value
    return total


def f_rate(points: List[Point]) -> Optional[float]:
    """Per-second increase of a counter between the first and the last point of the window."""
    increase = f_increase(points)
    if increase is None:
        return None
    elapsed_ms = points[-1][0] - points[0][0]
    if elapsed_ms <= 0:
        return None
    return increase / (elapsed_ms / MS_PER_SECOND)


def f_quantile(points: List[Point], q: float) -> Optional[float]:
    return stats.quantile(points, q)


def f_median(points: List[Point]) -> Optional[float]:
    return stats.median(points)


def f_stddev(points: List[Point]) -> Optional[float]:
    return stats.stddev(points)


# name -> (function, number of numeric arguments)
FUNCTIONS: Dict[str, Tuple[Function, int]] = {
    "avg": (f_avg, 0),
    "sum": (f_sum, 0),
    "min": (f_min, 0),
    "max": (f_max, 0),
    "count": (f_count, 0),
    "first": (f_first, 0),
    "last": (f_last, 0),
    "delta": (f_delta, 0),
    "increase": (f_increase, 0),
    "rate": (f_rate, 0),
    "quantile": (f_quantile, 1),
    "median": (f_median, 0),
    "stddev": (f_stddev, 0),
}


def check_call(name: str, args: Sequence[float]) -> None:
    if name not in FUNCTIONS:
        raise QueryError(f"unknown function {name!r}")
    expected = FUNCTIONS[name][1]
    if len(args) != expected:
        raise QueryError(f"{name}() takes {expected} numeric argument(s), got {len(args)}")


def apply(name: str, points: List[Point], args: Sequence[float] = ()) -> Optional[float]:
    check_call(name, args)
    function, _ = FUNCTIONS[name]
    return function(points, *args)
