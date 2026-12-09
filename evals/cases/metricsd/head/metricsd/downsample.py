"""Downsampling: replace old raw points by one point per time bucket.

``metricsd downsample --older-than 30d --width 1h --agg avg`` keeps recent data at full resolution
and shrinks the old part of every series: the raw points of each whole bucket that lies before
the cutoff are replaced by a single point, stamped with the bucket start, whose value is the
chosen aggregation (see aggregate.py) of the bucket's values. Running it again over data that is
already downsampled to the same width changes nothing for ``avg``, ``min``, ``max``, ``first``
and ``last``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from .aggregate import get_aggregation
from .buckets import bucket_start, check_width, split_into_buckets
from .model import Point, SeriesKey
from .store import SeriesStore


@dataclass
class DownsampleReport:
    cutoff: int
    series: int = 0
    points_before: int = 0
    points_after: int = 0

    @property
    def removed(self) -> int:
        return self.points_before - self.points_after


def downsample_points(points: Sequence[Point], width_ms: int, agg: str = "avg") -> List[Point]:
    """One point per bucket, stamped with the bucket start; ``points`` must be sorted."""
    aggregation = get_aggregation(agg)
    return [(start, aggregation(values)) for start, values in split_into_buckets(points, width_ms)]


def downsample(
    store: SeriesStore,
    cutoff_ms: int,
    width_ms: int,
    agg: str = "avg",
    keys: Optional[Sequence[SeriesKey]] = None,
    dry_run: bool = False,
) -> DownsampleReport:
    """Downsample every series (or ``keys``) before ``cutoff_ms``.

    The cutoff is moved back to a bucket boundary: the bucket that contains the cutoff still holds
    recent points and is left as it is.
    """
    check_width(width_ms)
    get_aggregation(agg)
    cutoff = bucket_start(cutoff_ms, width_ms)
    report = DownsampleReport(cutoff)
    for key in store.keys() if keys is None else keys:
        if dry_run:
            points = store.range(key, None, cutoff)
            before, after = len(points), len(downsample_points(points, width_ms, agg))
        else:
            before, after = store.rewrite_before(key, cutoff, lambda p: downsample_points(p, width_ms, agg))
        if before:
            report.series += 1
            report.points_before += before
            report.points_after += after
    return report
