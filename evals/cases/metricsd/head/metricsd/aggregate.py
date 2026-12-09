"""Aggregations over a list of values, shared by rollups and the CLI.

Every aggregation takes a non-empty sequence of floats and returns a float.
"""

from __future__ import annotations

from typing import Callable, Dict, Sequence

from .errors import ValidationError

Aggregation = Callable[[Sequence[float]], float]


def agg_avg(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def agg_sum(values: Sequence[float]) -> float:
    return float(sum(values))


def agg_min(values: Sequence[float]) -> float:
    return float(min(values))


def agg_max(values: Sequence[float]) -> float:
    return float(max(values))


def agg_count(values: Sequence[float]) -> float:
    return float(len(values))


def agg_first(values: Sequence[float]) -> float:
    return float(values[0])


def agg_last(values: Sequence[float]) -> float:
    return float(values[-1])


AGGREGATIONS: Dict[str, Aggregation] = {
    "avg": agg_avg,
    "sum": agg_sum,
    "min": agg_min,
    "max": agg_max,
    "count": agg_count,
    "first": agg_first,
    "last": agg_last,
}


def get_aggregation(name: str) -> Aggregation:
    try:
        return AGGREGATIONS[name]
    except KeyError:
        known = ", ".join(sorted(AGGREGATIONS))
        raise ValidationError(f"unknown aggregation {name!r} (known: {known})") from None


def aggregate(name: str, values: Sequence[float]) -> float:
    if not values:
        raise ValueError("cannot aggregate an empty list")
    return get_aggregation(name)(values)
