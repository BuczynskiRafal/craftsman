"""Statistics over stored runs: success rate, mean duration and flaky jobs."""

from __future__ import annotations

from dataclasses import dataclass

from jobrunner.result import JobResult
from jobrunner.status import Status
from jobrunner.store import ResultStore


@dataclass(frozen=True)
class JobStats:
    name: str
    runs: int
    succeeded: int
    failed: int
    retried: int
    mean_duration: float

    @property
    def success_rate(self) -> float:
        ran = self.succeeded + self.failed
        return self.succeeded / ran if ran else 0.0


def job_results(store: ResultStore, name: str, limit: int | None = None) -> list[tuple[str, JobResult]]:
    """``(run_id, result)`` of ``name`` in the newest ``limit`` runs that have it, oldest first."""
    found: list[tuple[str, JobResult]] = []
    for run_id in reversed(store.run_ids()):
        result = store.load_run(run_id).result(name)
        if result is not None:
            found.append((run_id, result))
            if limit is not None and len(found) >= limit:
                break
    found.reverse()
    return found


def job_stats(store: ResultStore, name: str, limit: int | None = None) -> JobStats:
    results = [result for _, result in job_results(store, name, limit)]
    ran = [r for r in results if r.status in (Status.SUCCEEDED, Status.FAILED)]
    durations = [r.duration for r in ran]
    return JobStats(
        name=name,
        runs=len(results),
        succeeded=sum(1 for r in ran if r.ok),
        failed=sum(1 for r in ran if r.status is Status.FAILED),
        retried=sum(1 for r in ran if r.attempts > 1),
        mean_duration=sum(durations) / len(durations) if durations else 0.0,
    )


def flaky_jobs(store: ResultStore, names: list[str], window: int = 10) -> list[JobStats]:
    """Jobs that both succeeded and failed (or needed retries) in the last ``window`` runs."""
    flaky = []
    for name in names:
        stats = job_stats(store, name, window)
        if (stats.succeeded and stats.failed) or stats.retried:
            flaky.append(stats)
    return sorted(flaky, key=lambda s: (s.success_rate, s.name))
