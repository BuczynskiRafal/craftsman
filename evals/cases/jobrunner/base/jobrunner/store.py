"""The result store: one JSON record per run in a directory.

    <store>/<run_id>.json = {"run_id": ..., "summary": {...}, "metrics": {...}, "results": [...]}

Run ids start with a UTC timestamp, so sorting them sorts the runs by start time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from jobrunner import fsutil
from jobrunner.errors import StoreError
from jobrunner.result import JobResult


@dataclass
class RunRecord:
    run_id: str
    results: list[JobResult]
    summary: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)

    def result(self, name: str) -> JobResult | None:
        for result in self.results:
            if result.name == name:
                return result
        return None


class ResultStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, run_id: str) -> Path:
        if not run_id or "/" in run_id or "\\" in run_id or run_id.startswith("."):
            raise StoreError(f"invalid run id {run_id!r}")
        return self.root / f"{run_id}.json"

    def save_run(
        self,
        run_id: str,
        results: Iterable[JobResult],
        summary: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> Path:
        path = self._path(run_id)
        record = {
            "run_id": run_id,
            "summary": summary or {},
            "metrics": metrics or {},
            "results": [r.to_dict() for r in results],
        }
        fsutil.atomic_write_json(path, record)
        return path

    def load_run(self, run_id: str) -> RunRecord:
        path = self._path(run_id)
        try:
            data = fsutil.read_json(path)
        except FileNotFoundError:
            raise StoreError(f"no run {run_id}") from None
        except json.JSONDecodeError as exc:
            raise StoreError(f"{path}: {exc}") from None
        try:
            results = [JobResult.from_dict(item) for item in data["results"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise StoreError(f"{path}: bad record: {exc}") from None
        return RunRecord(data.get("run_id", run_id), results, data.get("summary", {}), data.get("metrics", {}))

    def run_ids(self) -> list[str]:
        """Every stored run id, oldest first."""
        if not self.root.is_dir():
            return []
        return sorted(p.stem for p in self.root.glob("*.json") if not p.name.startswith("."))

    def latest(self) -> RunRecord | None:
        ids = self.run_ids()
        return self.load_run(ids[-1]) if ids else None

    def prune(self, keep: int) -> list[str]:
        """Delete all but the newest ``keep`` records; returns the deleted run ids."""
        if keep < 0:
            raise ValueError("keep must be >= 0")
        ids = self.run_ids()
        doomed = ids[: max(len(ids) - keep, 0)]
        for run_id in doomed:
            self._path(run_id).unlink(missing_ok=True)
        return doomed
