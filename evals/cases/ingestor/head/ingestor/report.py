"""The run report of a pipeline."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

from . import record as rec
from . import types
from .fsutil import atomic_write_text
from .streams import peek


@dataclass
class RunReport:
    """What a pipeline run did. Durations are in milliseconds.

    For a resumed run, ``resumed_from`` is the input offset the run started at and the counters
    cover only this run; ``records_out`` is the number of records this run appended. ``error`` is
    the message of the error that stopped a failed run.
    """

    input_path: str = ""
    output_path: str = ""
    records_in: int = 0
    records_out: int = 0
    rejected: int = 0
    duplicates_removed: int = 0
    enriched: int = 0
    lookup_missing: int = 0
    lookup_dropped: int = 0
    lookup_reloads: int = 0
    duration_ms: float = 0.0
    resumed_from: int = 0
    checkpoints: int = 0
    sample: list = field(default_factory=list)
    cache: dict = field(default_factory=dict)
    stages: list = field(default_factory=list)
    error: str = ""

    @property
    def records_dropped(self) -> int:
        """Records that were read but not written (rejects, filters, duplicates, lookups)."""
        return self.records_in - self.records_out

    @property
    def failed(self) -> bool:
        return bool(self.error)

    def capture_sample(self, records: Iterable[dict], size: int) -> Iterator[dict]:
        """Keep copies of the first ``size`` records of ``records`` as the sample.

        Returns the stream to continue with; it still starts with the sampled records.
        """
        head, stream = peek(records, size)
        self.sample = [rec.copy_record(r) for r in head]
        return stream

    def to_dict(self) -> dict:
        data = asdict(self)
        data["records_dropped"] = self.records_dropped
        data["failed"] = self.failed
        data["sample"] = [{k: types.to_json_value(v) for k, v in r.items()} for r in self.sample]
        return data

    def format_text(self) -> str:
        lines = [
            f"input:      {self.input_path}",
            f"output:     {self.output_path}",
            f"read:       {self.records_in}",
            f"written:    {self.records_out}",
            f"rejected:   {self.rejected}",
            f"duplicates: {self.duplicates_removed}",
        ]
        if self.enriched or self.lookup_missing:
            lines.append(f"enriched:   {self.enriched} ({self.lookup_missing} keys not found)")
        if self.resumed_from:
            lines.append(f"resumed at: record {self.resumed_from}")
        lines.append(f"duration:   {self.duration_ms:.1f} ms")
        if self.failed:
            lines.append(f"FAILED:     {self.error}")
        if self.stages:
            lines.append("stages:")
            width = max(len(s["name"]) for s in self.stages)
            for stage in self.stages:
                line = f"  {stage['name']:<{width}}  {stage['records_out']:>8} out  {stage['elapsed_ms']:>9.1f} ms"
                if stage["errors"]:
                    line += f"  {stage['errors']} error(s): {stage['last_error']}"
                lines.append(line)
        return "\n".join(lines)

    def write_json(self, path: str | Path) -> None:
        atomic_write_text(path, json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n")
