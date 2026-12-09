"""Status of a job, in a run and in the state file."""

from __future__ import annotations

from enum import Enum


class Status(str, Enum):
    """What happened to a job.

    ``PENDING`` is the status of a job that has not run yet (or was reset). ``RUNNING`` is the
    status of a job a worker is executing; the state file holds it while a run is in progress.
    Every other status is terminal for one run: a job that ran ends ``SUCCEEDED`` or ``FAILED``, a
    job whose dependency did not succeed is ``SKIPPED``, and a job that never started because the
    run stopped early (fail fast) is ``CANCELLED``.
    """

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"

    def __str__(self) -> str:
        return self.value


TERMINAL = frozenset({Status.SUCCEEDED, Status.FAILED, Status.SKIPPED, Status.CANCELLED})

#: Statuses that mean "this job did not produce its output".
UNSUCCESSFUL = frozenset({Status.FAILED, Status.SKIPPED, Status.CANCELLED})


def parse_status(text: str) -> Status:
    """The status named ``text`` (case-insensitive); ValueError for an unknown name."""
    try:
        return Status(text.strip().lower())
    except ValueError:
        known = ", ".join(s.value for s in Status)
        raise ValueError(f"unknown status {text!r} (known: {known})") from None


def is_terminal(status: Status) -> bool:
    return status in TERMINAL


def is_active(status: Status) -> bool:
    """True for a job that has started but not finished."""
    return status is Status.RUNNING
