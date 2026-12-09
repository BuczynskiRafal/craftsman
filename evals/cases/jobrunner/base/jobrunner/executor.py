"""Run the jobs of a graph, one after the other.

The executor owns everything that happens during a run: it decides which job goes next, calls the
job function with a :class:`JobContext`, retries failed attempts with the job's policy, fires the
hooks, counts metrics and records every result in the state (in memory; the runner saves it).

A job whose dependency did not succeed is SKIPPED. With ``fail_fast`` the first failure stops the
run and every job that has not started is CANCELLED. An exception from a job function fails the
job (and is never raised to the caller); a :class:`HookError` from a strict hook aborts the run
and propagates.
"""

from __future__ import annotations

import logging
from typing import Any, Collection

from jobrunner.clock import Clock, SystemClock
from jobrunner.context import JobContext
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.job import Job
from jobrunner.metrics import Metrics
from jobrunner.result import JobResult, describe_error
from jobrunner.state import StateFile
from jobrunner.status import Status

log = logging.getLogger("jobrunner.executor")


class SequentialExecutor:
    def __init__(
        self,
        graph: Graph,
        hooks: HookManager | None = None,
        metrics: Metrics | None = None,
        state: StateFile | None = None,
        clock: Clock | None = None,
        fail_fast: bool = False,
    ) -> None:
        self.graph = graph
        self.hooks = hooks if hooks is not None else HookManager()
        self.metrics = metrics if metrics is not None else Metrics()
        self.state = state
        self.clock = clock if clock is not None else SystemClock()
        self.fail_fast = fail_fast

    def run(self, run_id: str, satisfied: Collection[str] = ()) -> list[JobResult]:
        """Run every job of the graph; returns one result per job, in the order the jobs ran.

        ``satisfied`` names jobs outside the graph that count as succeeded (dependencies that are
        not part of this run but succeeded earlier).
        """
        outcome: dict[str, Status] = {name: Status.SUCCEEDED for name in satisfied}
        outputs: dict[str, Any] = {}
        results: list[JobResult] = []
        stopped = False
        self.hooks.fire("run_start", run_id=run_id, jobs=self.graph.names())
        for job in self.graph.topological_order():
            if stopped:
                result = JobResult.cancelled(job.name, self.clock.now())
            else:
                blocker = self._blocker(job, outcome)
                if blocker is not None:
                    result = JobResult.skipped(job.name, self.clock.now(), f"dependency {blocker} did not succeed")
                else:
                    upstream = {dep: outputs.get(dep) for dep in job.deps}
                    result = self._run_job(job, run_id, upstream)
            outcome[job.name] = result.status
            if result.ok:
                outputs[job.name] = result.output
            self._record(job, run_id, result)
            results.append(result)
            if result.status is Status.FAILED and self.fail_fast:
                stopped = True
        self.hooks.fire("run_end", run_id=run_id, results=list(results))
        return results

    @staticmethod
    def _blocker(job: Job, outcome: dict[str, Status]) -> str | None:
        """The first dependency of ``job`` that did not succeed (or is unknown), else None."""
        for dep in job.deps:
            if outcome.get(dep) is not Status.SUCCEEDED:
                return dep
        return None

    def _record(self, job: Job, run_id: str, result: JobResult) -> None:
        if self.state is not None:
            self.state.set_result(result, run_id)
        if result.status in (Status.SKIPPED, Status.CANCELLED):
            self.metrics.incr(f"jobs.{result.status.value}")
            self.hooks.fire("job_skip", run_id=run_id, job=job, result=result)

    def _run_job(self, job: Job, run_id: str, upstream: dict[str, Any]) -> JobResult:
        policy = job.retry
        started_at = self.clock.now()
        self.metrics.incr("jobs.started")
        attempt = 0
        while True:
            attempt += 1
            ctx = JobContext(
                name=job.name,
                run_id=run_id,
                attempt=attempt,
                params=job.params,
                upstream=upstream,
                timeout=job.timeout,
                clock=self.clock,
            )
            self.hooks.fire("job_start", run_id=run_id, job=job, attempt=attempt)
            t0 = self.clock.monotonic()
            try:
                output = job.func(ctx)
            except Exception as exc:
                self.metrics.observe("job.duration", self.clock.monotonic() - t0)
                error = describe_error(exc)
                if job.retry.should_retry(attempt, exc):
                    delay = policy.delay_for(attempt)
                    log.info("job %s attempt %d failed (%s), retrying in %.1fs", job.name, attempt, error, delay)
                    self.metrics.incr("job.retries")
                    self.hooks.fire("job_retry", run_id=run_id, job=job, attempt=attempt, delay=delay, error=error)
                    self.clock.sleep(delay)
                    continue
                result = JobResult(job.name, Status.FAILED, attempt, started_at, self.clock.now(), None, error)
                self.metrics.incr("jobs.failed")
                self.hooks.fire("job_failure", run_id=run_id, job=job, result=result)
                return result
            self.metrics.observe("job.duration", self.clock.monotonic() - t0)
            result = JobResult(job.name, Status.SUCCEEDED, attempt, started_at, self.clock.now(), output)
            self.metrics.incr("jobs.succeeded")
            self.hooks.fire("job_success", run_id=run_id, job=job, result=result)
            return result
