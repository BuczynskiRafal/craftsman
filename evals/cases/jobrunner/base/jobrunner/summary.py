"""The summary of a run: counts, timing, and the run's output.

The output of a run is the output of its last job (for a pipeline, its final step); ``jobrunner
run --output FILE`` writes it and the run record keeps it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence

from jobrunner.result import JobResult
from jobrunner.status import Status


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    total: int
    succeeded: int
    failed: int
    skipped: int
    cancelled: int
    attempts: int
    started_at: float | None
    finished_at: float | None
    last_job: str | None
    output: Any = None

    @property
    def ok(self) -> bool:
        """True when no job failed and none was skipped or cancelled because of a failure."""
        return self.failed == 0 and self.skipped == 0 and self.cancelled == 0

    @property
    def duration(self) -> float:
        if self.started_at is None or self.finished_at is None:
            return 0.0
        return max(self.finished_at - self.started_at, 0.0)

    @property
    def retries(self) -> int:
        ran = self.succeeded + self.failed
        return max(self.attempts - ran, 0)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RunSummary":
        return cls(**{key: data.get(key) for key in cls.__dataclass_fields__})


def summarize(run_id: str, results: Sequence[JobResult]) -> RunSummary:
    counts = {status: 0 for status in Status}
    for result in results:
        counts[result.status] += 1
    starts = [r.started_at for r in results if r.started_at is not None]
    ends = [r.finished_at for r in results if r.finished_at is not None]
    last = results[-1] if results else None
    return RunSummary(
        run_id=run_id,
        total=len(results),
        succeeded=counts[Status.SUCCEEDED],
        failed=counts[Status.FAILED],
        skipped=counts[Status.SKIPPED],
        cancelled=counts[Status.CANCELLED],
        attempts=sum(r.attempts for r in results),
        started_at=min(starts) if starts else None,
        finished_at=max(ends) if ends else None,
        last_job=last.name if last is not None else None,
        output=last.output if last is not None and last.ok else None,
    )


def exit_code(summary: RunSummary) -> int:
    """0 when the run is ok, 1 otherwise."""
    return 0 if summary.ok else 1
