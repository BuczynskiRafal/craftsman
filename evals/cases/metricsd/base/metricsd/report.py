"""A summary of the store: one row per series with its size, time span and last value."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .fmt import format_value, table
from .model import SeriesKey, format_key
from .store import SeriesStore
from .timeutil import format_duration, format_timestamp


@dataclass(frozen=True)
class SeriesSummary:
    key: SeriesKey
    points: int
    first_ts: float
    last_ts: float
    last_value: float


def summarize(store: SeriesStore, name: Optional[str] = None) -> List[SeriesSummary]:
    summaries = []
    for key, points in store.dump():
        if not points or (name is not None and key[0] != name):
            continue
        summaries.append(SeriesSummary(key, len(points), points[0][0], points[-1][0], points[-1][1]))
    return summaries


def render(summaries: List[SeriesSummary], now: float) -> str:
    """The report table; ``age`` is how long ago the last point was taken."""
    rows = []
    for s in summaries:
        age = format_duration(max(now - s.last_ts, 0))
        rows.append(
            [
                format_key(s.key),
                s.points,
                format_timestamp(s.first_ts),
                format_timestamp(s.last_ts),
                age,
                format_value(s.last_value),
            ]
        )
    total = sum(s.points for s in summaries)
    text = table(["series", "points", "first", "last", "age", "value"], rows, numeric=(1, 5))
    return text + f"\n{len(summaries)} series, {total} points"
