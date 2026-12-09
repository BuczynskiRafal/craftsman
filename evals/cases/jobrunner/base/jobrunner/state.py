"""The state file: what happened to each job the last time it ran.

    {
      "version": 1,
      "last_run": "20240101T120000-3f2a",
      "jobs": {"build": {"status": "succeeded", "attempts": 1, "finished_at": 1700000000.0,
                          "error": null, "run_id": "20240101T120000-3f2a"}}
    }

``--resume`` skips jobs whose last status is ``succeeded``. The file is written with
``fsutil.atomic_write_json`` (see CONTRIBUTING.md).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from jobrunner import fsutil
from jobrunner.errors import StateFileError
from jobrunner.result import JobResult
from jobrunner.status import Status, parse_status

VERSION = 1


class StateFile:
    def __init__(self, path: Path, jobs: dict[str, dict[str, Any]] | None = None, last_run: str | None = None) -> None:
        self.path = Path(path)
        self._jobs: dict[str, dict[str, Any]] = jobs if jobs is not None else {}
        self.last_run = last_run

    @classmethod
    def load(cls, path: Path) -> "StateFile":
        """The state at ``path``; an empty state when the file does not exist."""
        try:
            data = fsutil.read_json(path, default=None)
        except json.JSONDecodeError as exc:
            raise StateFileError(f"{path}: corrupt state file: {exc}") from None
        if data is None:
            return cls(path)
        if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("jobs"), dict):
            raise StateFileError(f"{path}: not a jobrunner state file (version {VERSION})")
        jobs = {}
        for name, entry in data["jobs"].items():
            try:
                parse_status(str(entry["status"]))
            except (KeyError, TypeError, ValueError):
                raise StateFileError(f"{path}: bad entry for job {name}") from None
            jobs[str(name)] = dict(entry)
        return cls(path, jobs, data.get("last_run"))

    # --- reading ------------------------------------------------------------------------------

    def status(self, name: str) -> Status:
        entry = self._jobs.get(name)
        return parse_status(entry["status"]) if entry else Status.PENDING

    def entry(self, name: str) -> dict[str, Any]:
        """A copy of the stored entry of ``name`` (empty dict for an unknown job)."""
        return dict(self._jobs.get(name, {}))

    def names(self) -> list[str]:
        return sorted(self._jobs)

    def succeeded(self) -> set[str]:
        return {name for name, entry in self._jobs.items() if entry.get("status") == Status.SUCCEEDED.value}

    def is_empty(self) -> bool:
        return not self._jobs

    # --- writing ------------------------------------------------------------------------------

    def begin_run(self, run_id: str) -> None:
        self.last_run = run_id

    def set_result(self, result: JobResult, run_id: str | None = None) -> None:
        self._jobs[result.name] = {
            "status": result.status.value,
            "attempts": result.attempts,
            "finished_at": result.finished_at,
            "error": result.error,
            "run_id": run_id or self.last_run,
        }

    def reset(self, names: Iterable[str] | None = None) -> list[str]:
        """Forget ``names`` (every job when None); returns the names that were known."""
        targets = list(self._jobs) if names is None else [n for n in names if n in self._jobs]
        for name in targets:
            del self._jobs[name]
        return sorted(targets)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "last_run": self.last_run,
            "jobs": {name: dict(entry) for name, entry in sorted(self._jobs.items())},
        }

    def save(self) -> None:
        fsutil.atomic_write_json(self.path, self.to_dict())
