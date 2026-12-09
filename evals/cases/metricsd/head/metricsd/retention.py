"""Retention: how long raw points and rollup rows are kept.

Ages are seconds, like every duration in metricsd (CONTRIBUTING.md, "Time"). The ``retention``
section of the configuration may set ``raw`` and ``rollups`` as duration strings; a missing key
means the default (raw points 7 days, rollups 90 days).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

from .errors import ConfigError
from .rollup import RollupStore
from .store import SeriesStore
from .timeutil import parse_duration

DEFAULT_RAW_MAX_AGE = 7 * 24 * 3600
DEFAULT_ROLLUP_MAX_AGE = 90 * 24 * 3600


@dataclass(frozen=True)
class RetentionReport:
    raw_cutoff: float
    rollup_cutoff: float
    raw_removed: int
    rollups_removed: int


@dataclass(frozen=True)
class RetentionPolicy:
    raw_max_age: float = DEFAULT_RAW_MAX_AGE
    rollup_max_age: float = DEFAULT_ROLLUP_MAX_AGE

    @classmethod
    def from_config(cls, section: Mapping[str, Any]) -> "RetentionPolicy":
        unknown = set(section) - {"raw", "rollups"}
        if unknown:
            raise ConfigError(f"unknown retention keys: {', '.join(sorted(unknown))}")
        raw = section.get("raw")
        rollups = section.get("rollups")
        policy = cls(
            raw_max_age=parse_duration(str(raw)) if raw else DEFAULT_RAW_MAX_AGE,
            rollup_max_age=parse_duration(str(rollups)) if rollups else DEFAULT_ROLLUP_MAX_AGE,
        )
        if policy.raw_max_age <= 0 or policy.rollup_max_age <= 0:
            raise ConfigError("retention ages must be positive")
        if policy.rollup_max_age < policy.raw_max_age:
            raise ConfigError("rollups must be kept at least as long as raw points")
        return policy

    def cutoffs(self, now: float) -> Tuple[float, float]:
        """(raw cutoff, rollup cutoff): data strictly older than these is removed."""
        return now - self.raw_max_age, now - self.rollup_max_age

    def apply(self, store: SeriesStore, rollups: Optional[RollupStore], now: float) -> RetentionReport:
        raw_cutoff, rollup_cutoff = self.cutoffs(now)
        raw_removed = store.delete_before(raw_cutoff)
        rollups_removed = rollups.delete_before(rollup_cutoff) if rollups is not None else 0
        return RetentionReport(raw_cutoff, rollup_cutoff, raw_removed, rollups_removed)

    def preview(self, store: SeriesStore, now: float) -> int:
        """How many raw points :meth:`apply` would remove at ``now``."""
        raw_cutoff, _ = self.cutoffs(now)
        return store.count_before(raw_cutoff)
