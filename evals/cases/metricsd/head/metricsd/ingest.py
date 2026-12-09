"""Ingest: validate samples, stamp the ones without a timestamp and write them to the store.

The ingestor rejects (and reports) samples instead of raising, so one bad line in a batch does not
lose the rest of the batch. A sample is rejected when it fails validation, when it is older than
``max_age_ms`` (if set) or when it is more than ``max_future_ms`` ahead of the clock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from .clock import Clock
from .errors import ParseError, ValidationError
from .lineproto import parse_line
from .model import Sample, series_key
from .store import SeriesStore
from .validation import validate_sample

DEFAULT_MAX_FUTURE_MS = 5 * 60 * 1000


@dataclass
class Rejection:
    reason: str
    line: Optional[int] = None
    sample: Optional[Sample] = None

    def __str__(self) -> str:
        where = f"line {self.line}: " if self.line is not None else ""
        return where + self.reason


@dataclass
class IngestReport:
    accepted: int = 0
    rejected: List[Rejection] = field(default_factory=list)

    def merge(self, other: "IngestReport") -> None:
        self.accepted += other.accepted
        self.rejected.extend(other.rejected)


class Ingestor:
    """Writes samples into a store on behalf of one source."""

    def __init__(
        self,
        store: SeriesStore,
        clock: Clock,
        *,
        max_age_ms: Optional[int] = None,
        max_future_ms: int = DEFAULT_MAX_FUTURE_MS,
        default_labels: Optional[Dict[str, str]] = None,
    ) -> None:
        self.store = store
        self.clock = clock
        self.max_age_ms = max_age_ms
        self.max_future_ms = max_future_ms
        self.default_labels = dict(default_labels or {})

    def _check_time(self, ts_ms: int, now_ms: int) -> Optional[str]:
        if self.max_age_ms is not None and ts_ms < now_ms - self.max_age_ms:
            return "sample is too old"
        if ts_ms > now_ms + self.max_future_ms:
            return "sample is in the future"
        return None

    def _labels(self, sample: Sample) -> Dict[str, str]:
        if not self.default_labels:
            return sample.labels
        merged = dict(self.default_labels)
        merged.update(sample.labels)
        return merged

    def ingest_one(self, sample: Sample, now_ms: int, line: Optional[int] = None) -> Optional[Rejection]:
        """Ingest one sample at time ``now_ms``; returns the rejection, or None when it was stored."""
        try:
            validate_sample(sample)
        except ValidationError as exc:
            return Rejection(str(exc), line, sample)
        ts_ms = now_ms if sample.ts is None else int(sample.ts)
        problem = self._check_time(ts_ms, now_ms)
        if problem is not None:
            return Rejection(problem, line, sample)
        self.store.append(series_key(sample.name, self._labels(sample)), ts_ms, float(sample.value))
        return None

    def ingest(self, samples: Iterable[Sample]) -> IngestReport:
        report = IngestReport()
        now_ms = self.clock.now_ms()
        for sample in samples:
            rejection = self.ingest_one(sample, now_ms)
            if rejection is None:
                report.accepted += 1
            else:
                report.rejected.append(rejection)
        return report

    def ingest_lines(self, lines: Iterable[str]) -> IngestReport:
        """Ingest line protocol text; a line that does not parse is rejected, not fatal."""
        report = IngestReport()
        now_ms = self.clock.now_ms()
        for number, line in enumerate(lines, start=1):
            try:
                sample = parse_line(line)
            except ParseError as exc:
                report.rejected.append(Rejection(str(exc), number))
                continue
            if sample is None:
                continue
            rejection = self.ingest_one(sample, now_ms, number)
            if rejection is None:
                report.accepted += 1
            else:
                report.rejected.append(rejection)
        return report
