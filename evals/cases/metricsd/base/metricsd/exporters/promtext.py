"""Prometheus-style text exposition.

    # TYPE cpu gauge
    cpu{host="a"} 0.5 1709294400000

One ``# TYPE`` line per metric name, then one line per point. As in the Prometheus format, the
optional timestamp is an integer number of milliseconds since the epoch; metricsd timestamps are
seconds, so they are converted on the way out and on the way in.
"""

from __future__ import annotations

import math
from typing import Iterable, Iterator, List, Optional, TextIO

from ..errors import ParseError
from ..labels import format_labels
from ..lineproto import parse_line
from ..model import Sample, SeriesKey
from ..store import SeriesStore


def to_millis(ts: float) -> int:
    return int(round(ts * 1000))


def from_millis(ms: float) -> float:
    return ms / 1000.0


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
    start: Optional[float] = None,
    end: Optional[float] = None,
    timestamps: bool = True,
) -> int:
    """Write the points of ``keys`` (all series if None) in ``[start, end)``; returns the sample count."""
    count = 0
    current_name = None
    for key in store.keys() if keys is None else sorted(keys):
        if key[0] != current_name:
            current_name = key[0]
            out.write(f"# TYPE {current_name} gauge\n")
        series = key[0] + format_labels(key[1])
        for ts, value in store.range(key, start, end):
            line = f"{series} {_format_value(value)}"
            if timestamps:
                line += f" {to_millis(ts)}"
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
        if sample is None:
            continue
        if sample.ts is not None:
            sample.ts = from_millis(sample.ts)
        yield sample
