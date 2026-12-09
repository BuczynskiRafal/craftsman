"""The state file: what happened to each job the last time it ran.

    {
      "version": 1,
      "last_run": "20240101T120000-3f2a",
      "in_progress": false,
      "jobs": {"build": {"status": "succeeded", "attempts": 1, "finished_at": 1700000000.0,
                          "error": null, "run_id": "20240101T120000-3f2a"}}
    }

``--resume`` skips jobs whose last status is ``succeeded``. The runner saves the file with
``fsutil.atomic_write_json`` (see CONTRIBUTING.md) when a run ends; during a run the executor
writes checkpoints, with ``in_progress`` set, so that an interrupted run can be resumed.

A StateFile is shared by the worker threads of a run: every method takes the state's lock.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

from jobrunner import fsutil
from jobrunner.errors import StateFileError
from jobrunner.result import JobResult
from jobrunner.status import Status, parse_status

VERSION = 1


@contextmanager
def _holding(lock: threading.Lock, timeout: float) -> Iterator[bool]:
    """Hold ``lock`` for the ``with`` block; yields False (and holds nothing) if it stays busy."""
    acquired = lock.acquire(timeout=timeout)
    yield acquired
    if acquired:
        lock.release()


class StateFile:
    #: Seconds a checkpoint waits for the lock before it gives up (it is retried later).
    lock_timeout = 1.0

    def __init__(
        self,
        path: Path,
        jobs: dict[str, dict[str, Any]] | None = None,
        last_run: str | None = None,
        in_progress: bool = False,
    ) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = jobs if jobs is not None else {}
        self.last_run = last_run
        self.in_progress = in_progress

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
        return cls(path, jobs, data.get("last_run"), bool(data.get("in_progress", False)))

    # --- reading ------------------------------------------------------------------------------

    def status(self, name: str) -> Status:
        with self._lock:
            entry = self._jobs.get(name)
            return parse_status(entry["status"]) if entry else Status.PENDING

    def entry(self, name: str) -> dict[str, Any]:
        """A copy of the stored entry of ``name`` (empty dict for an unknown job)."""
        with self._lock:
            return dict(self._jobs.get(name, {}))

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._jobs)

    def succeeded(self) -> set[str]:
        with self._lock:
            return {name for name, entry in self._jobs.items() if entry.get("status") == Status.SUCCEEDED.value}

    def running(self) -> set[str]:
        """Jobs that were running when the state was last written."""
        with self._lock:
            return {name for name, entry in self._jobs.items() if entry.get("status") == Status.RUNNING.value}

    def is_empty(self) -> bool:
        with self._lock:
            return not self._jobs

    # --- writing ------------------------------------------------------------------------------

    def begin_run(self, run_id: str) -> None:
        with self._lock:
            self.last_run = run_id
            self.in_progress = True

    def end_run(self) -> None:
        with self._lock:
            self.in_progress = False

    def mark_running(self, name: str, run_id: str | None = None) -> None:
        """Record that a worker started ``name``; attempts and errors of the last run are kept."""
        with self._lock:
            entry = self._jobs.setdefault(name, {})
            entry["status"] = Status.RUNNING.value
            entry["run_id"] = run_id or self.last_run

    def set_result(self, result: JobResult, run_id: str | None = None) -> None:
        with self._lock:
            self._jobs[result.name] = {
                "status": result.status.value,
                "attempts": result.attempts,
                "finished_at": result.finished_at,
                "error": result.error,
                "run_id": run_id or self.last_run,
            }

    def reset(self, names: Iterable[str] | None = None) -> list[str]:
        """Forget ``names`` (every job when None); returns the names that were known."""
        with self._lock:
            targets = list(self._jobs) if names is None else [n for n in names if n in self._jobs]
            for name in targets:
                del self._jobs[name]
            return sorted(targets)

    def _write(self, data: dict[str, Any]) -> None:
        """Write a checkpoint: the JSON goes to a temp file, which then replaces the state file.

        Unlike :meth:`save` this does not fsync: checkpoints are frequent, and losing the newest
        one to a power cut only means that a few finished jobs run again.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as fh:
            fh.write(fsutil.dump_json(data))
        shutil.move(fh.name, self.path)

    def _snapshot(self) -> dict[str, Any]:
        """The serialisable form; the caller holds the lock."""
        return {
            "version": VERSION,
            "last_run": self.last_run,
            "in_progress": self.in_progress,
            "jobs": {name: dict(entry) for name, entry in sorted(self._jobs.items())},
        }

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot()

    def save(self) -> None:
        fsutil.atomic_write_json(self.path, self.to_dict())

    def checkpoint(self) -> bool:
        """Write the state of a run in progress.

        The lock is held while writing, so a checkpoint never interleaves with an update and two
        checkpoints are written in order. Returns False without writing when the lock is busy for
        longer than ``lock_timeout``; the executor then tries again at its next checkpoint.
        """
        with _holding(self._lock, self.lock_timeout) as acquired:
            if not acquired:
                return False
            self._write(self._snapshot())
        return True
