"""The result of one job in one run."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from jobrunner.status import Status, parse_status


@dataclass
class JobResult:
    """Outcome of a job.

    Timestamps are wall-clock epoch seconds (``Clock.now``). A job that never started (skipped or
    cancelled) has ``started_at`` and ``finished_at`` equal to the moment it was given up on, so
    every result has both timestamps and a duration of at least 0. ``worker`` is the name of the
    worker thread that ran the job (None for a job that did not run).
    """

    name: str
    status: Status
    attempts: int = 0
    started_at: float | None = None
    finished_at: float | None = None
    output: Any = None
    error: str | None = None
    worker: str | None = None

    @property
    def duration(self) -> float:
        """Seconds between start and end, 0.0 when either is unknown."""
        if self.started_at is None or self.finished_at is None:
            return 0.0
        return max(self.finished_at - self.started_at, 0.0)

    @property
    def ok(self) -> bool:
        return self.status is Status.SUCCEEDED

    @property
    def ran(self) -> bool:
        """True when at least one attempt of the job was started."""
        return self.attempts > 0

    @classmethod
    def skipped(cls, name: str, at: float, reason: str) -> "JobResult":
        return cls(name, Status.SKIPPED, 0, at, at, None, reason)

    @classmethod
    def cancelled(cls, name: str, at: float, reason: str = "run stopped") -> "JobResult":
        return cls(name, Status.CANCELLED, 0, at, at, None, reason)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "attempts": self.attempts,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "output": self.output,
            "error": self.error,
            "worker": self.worker,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "JobResult":
        return cls(
            name=str(data["name"]),
            status=parse_status(str(data["status"])),
            attempts=int(data.get("attempts", 0)),
            started_at=data.get("started_at"),
            finished_at=data.get("finished_at"),
            output=data.get("output"),
            error=data.get("error"),
            worker=data.get("worker"),
        )


def describe_error(error: BaseException) -> str:
    """One line for a job's exception: ``Type: message``."""
    text = str(error).strip().splitlines()[0] if str(error).strip() else ""
    return f"{type(error).__name__}: {text}" if text else type(error).__name__
