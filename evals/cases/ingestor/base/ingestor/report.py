"""The run report of a pipeline."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import types
from .fsutil import atomic_write_text


@dataclass
class RunReport:
    """What a pipeline run did. Durations are in milliseconds."""

    input_path: str = ""
    output_path: str = ""
    records_in: int = 0
    records_out: int = 0
    rejected: int = 0
    duplicates_removed: int = 0
    enriched: int = 0
    lookup_missing: int = 0
    lookup_dropped: int = 0
    duration_ms: float = 0.0
    sample: list = field(default_factory=list)
    cache: dict = field(default_factory=dict)

    @property
    def records_dropped(self) -> int:
        """Records that were read but not written (rejects, filters, duplicates, lookups)."""
        return self.records_in - self.records_out

    def to_dict(self) -> dict:
        data = asdict(self)
        data["records_dropped"] = self.records_dropped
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
        lines.append(f"duration:   {self.duration_ms:.1f} ms")
        return "\n".join(lines)

    def write_json(self, path: str | Path) -> None:
        atomic_write_text(path, json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n")
