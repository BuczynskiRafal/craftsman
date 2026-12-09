"""JSON lines: one object per point or rollup row.

Point:   {"name": "cpu", "labels": {"host": "a"}, "ts": 1709294400.0, "value": 0.5}
Rollup:  {"name": "cpu", "labels": {...}, "ts": 1709294400.0, "width": 300.0,
          "count": 5, "sum": 2.5, "min": 0.1, "max": 0.9, "last": 0.4}

``ts`` is seconds since the epoch; a rollup row is stamped with the start of its bucket
(docs/formats.md). Keys are written sorted so that exports are byte-for-byte reproducible.
"""

from __future__ import annotations

import json
from typing import Dict, Iterable, Iterator, List, Optional, TextIO

from ..errors import ParseError
from ..model import Sample, SeriesKey, key_labels
from ..rollup import RollupRow
from ..store import SeriesStore


def _dumps(obj: Dict[str, object]) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def export_points(
    store: SeriesStore,
    out: TextIO,
    keys: Optional[List[SeriesKey]] = None,
    start: Optional[float] = None,
    end: Optional[float] = None,
) -> int:
    """Write the points of ``keys`` (all series if None) in ``[start, end)``; returns the line count."""
    count = 0
    for key in store.keys() if keys is None else keys:
        labels = key_labels(key)
        for ts, value in store.range(key, start, end):
            out.write(_dumps({"name": key[0], "labels": labels, "ts": ts, "value": value}) + "\n")
            count += 1
    return count


def export_rollups(rollups: Dict[SeriesKey, List[RollupRow]], out: TextIO) -> int:
    count = 0
    for key in sorted(rollups):
        labels = key_labels(key)
        for row in rollups[key]:
            out.write(
                _dumps(
                    {
                        "name": key[0],
                        "labels": labels,
                        "ts": row.start,
                        "width": row.width,
                        "count": row.count,
                        "sum": row.total,
                        "min": row.minimum,
                        "max": row.maximum,
                        "last": row.last,
                    }
                )
                + "\n"
            )
            count += 1
    return count


def read_points(lines: Iterable[str]) -> Iterator[Sample]:
    """Read point lines back as samples (rollup lines are not accepted)."""
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            sample = Sample(
                name=str(obj["name"]),
                value=float(obj["value"]),
                ts=float(obj["ts"]) if obj.get("ts") is not None else None,
                labels={str(k): str(v) for k, v in (obj.get("labels") or {}).items()},
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ParseError(f"line {number}: not a point object: {exc}") from None
        yield sample
