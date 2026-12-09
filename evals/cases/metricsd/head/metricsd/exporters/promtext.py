"""Prometheus-style text exposition.

    # TYPE cpu gauge
    cpu{host="a"} 0.5 1709294400000

One ``# TYPE`` line per metric name, then one line per point. As in the Prometheus format, the
optional timestamp is an integer number of milliseconds since the epoch, which is also how
metricsd stores timestamps.

Rollup rows are written as one gauge per statistic and bucket width, named
``<metric>:<stat>_<width>`` (``cpu:avg_5m``), with the labels of the series.
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, Iterator, List, Optional, TextIO

from ..errors import ParseError
from ..labels import format_labels
from ..lineproto import parse_line
from ..model import Sample, SeriesKey
from ..rollup import RollupRow
from ..store import SeriesStore
from ..timeutil import format_duration

ROLLUP_STATS = ("avg", "min", "max", "count")


def _format_value(value: float) -> str:
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "+Inf" if value > 0 else "-Inf"
    return repr(float(value))


def export_points(
    store: SeriesStore,
    out: TextIO,
    keys: Optional[List[SeriesKey]] = None,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None,
    timestamps: bool = True,
) -> int:
    """Write the points of ``keys`` (all series if None) in ``[start_ms, end_ms)``; returns the sample count."""
    count = 0
    current_name = None
    for key in store.keys() if keys is None else sorted(keys):
        if key[0] != current_name:
            current_name = key[0]
            out.write(f"# TYPE {current_name} gauge\n")
        series = key[0] + format_labels(key[1])
        for ts, value in store.range(key, start_ms, end_ms):
            line = f"{series} {_format_value(value)}"
            if timestamps:
                line += f" {ts}"
            out.write(line + "\n")
            count += 1
    return count


def rollup_metric(name: str, stat: str, width_ms: int) -> str:
    return f"{name}:{stat}_{format_duration(width_ms)}"


def export_rollups(rollups: Dict[SeriesKey, List[RollupRow]], out: TextIO) -> int:
    """Write rollup rows as gauges, grouped by metric; returns the sample count."""
    families: Dict[str, List[str]] = {}
    for key in sorted(rollups):
        labels = format_labels(key[1])
        for row in rollups[key]:
            for stat in ROLLUP_STATS:
                metric = rollup_metric(key[0], stat, row.width)
                line = f"{metric}{labels} {_format_value(row.stat(stat))} {row.end}"
                families.setdefault(metric, []).append(line)
    count = 0
    for metric in sorted(families):
        out.write(f"# TYPE {metric} gauge\n")
        for line in families[metric]:
            out.write(line + "\n")
            count += 1
    return count


def read_text(lines: Iterable[str]) -> Iterator[Sample]:
    """Read exposition text back as samples; ``# HELP``/``# TYPE`` and other comments are skipped."""
    for number, line in enumerate(lines, start=1):
        try:
            sample = parse_line(line)
        except ParseError as exc:
            raise ParseError(f"line {number}: {exc}") from None
        if sample is not None:
            yield sample
