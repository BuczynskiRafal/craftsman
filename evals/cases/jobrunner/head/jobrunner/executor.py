"""Run the jobs of a graph on a pool of worker threads.

The executor owns everything that happens during a run: it decides which jobs can start, hands
them to the workers, retries failed attempts with the job's policy, fires the hooks, counts
metrics, records every result in the state and checkpoints the state while the run goes on.

Threads. The scheduler loop runs on the thread that called :meth:`Executor.run`. It submits
every job that is ready to a ``ThreadPoolExecutor`` of ``workers`` threads and waits for any of
them to finish. A worker runs all attempts of one job, including the backoff sleeps between
them, so a job waiting for its retry keeps its worker. Shared state of the run (the outcome of
every job, the outputs, the metrics) is only touched under ``Executor._lock``; the state file and
the hooks have locks of their own.

A job whose dependency did not succeed is SKIPPED. With ``fail_fast`` the first failure stops the
run: jobs that are already running finish, every job that has not started is CANCELLED. An
exception from a job function fails the job (and is never raised to the caller); a
:class:`HookError` from a strict hook aborts the run and propagates.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any, Collection, Iterable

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


class Executor:
    """Runs a graph with up to ``workers`` jobs at the same time.

    ``checkpoint_interval`` is the minimum number of seconds between two checkpoints of the state
    file during the run (0 checkpoints after every finished job).
    """

    def __init__(
        self,
        graph: Graph,
        *,
        hooks: HookManager | None = None,
        metrics: Metrics | None = None,
        state: StateFile | None = None,
        clock: Clock | None = None,
        workers: int = 1,
        fail_fast: bool = False,
        checkpoint_interval: float = 2.0,
    ) -> None:
        if workers < 1:
            raise ValueError("workers must be at least 1")
        if checkpoint_interval < 0:
            raise ValueError("checkpoint_interval cannot be negative")
        self.graph = graph
        self.hooks = hooks if hooks is not None else HookManager()
        self.metrics = metrics if metrics is not None else Metrics()
        self.state = state
        self.clock = clock if clock is not None else SystemClock()
        self.workers = workers
        self.fail_fast = fail_fast
        self.checkpoint_interval = checkpoint_interval
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._outcome: dict[str, Status] = {}
        self._outputs: dict[str, Any] = {}
        self._unsatisfied: set[str] = set()
        self._last_checkpoint = 0.0

    # --- the scheduler (caller's thread) ------------------------------------------------------

    def run(self, run_id: str, satisfied: Collection[str] = ()) -> list[JobResult]:
        """Run every job of the graph; returns one result per job, in the order the jobs finished.

        ``satisfied`` names jobs outside the graph that count as succeeded (dependencies that are
        not part of this run but succeeded earlier).
        """
        with self._lock:
            self._outcome = {name: Status.SUCCEEDED for name in satisfied}
            self._outputs = {}
            # Outside dependencies that are not satisfied will never finish: count them as
            # settled so that their dependents come up (and are skipped) like any other.
            self._unsatisfied = self.graph.external_deps() - set(satisfied)
        self._stop.clear()
        self._last_checkpoint = self.clock.monotonic()
        results: list[JobResult] = []
        self.hooks.fire("run_start", run_id=run_id, jobs=self.graph.names())
        futures: dict[Future[JobResult], str] = {}
        with ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="jobrunner") as pool:
            try:
                while True:
                    self._schedule(pool, futures, run_id, results)
                    if not futures:
                        break
                    finished, _ = wait(futures, return_when=FIRST_COMPLETED)
                    for future in finished:
                        name = futures.pop(future)
                        if future.cancelled():
                            self._settle(JobResult.cancelled(name, self.clock.now()), run_id, results)
                            continue
                        try:
                            result = future.result()
                        except Exception:
                            log.exception("worker running %s stopped", name)
                            continue
                        self._settle(result, run_id, results)
                        if result.status is Status.FAILED and self.fail_fast:
                            self._stop_run(futures)
                    self._maybe_checkpoint()
            except BaseException:
                # A strict hook or Ctrl-C aborts the run: do not start what is still queued.
                self._stop_run(futures)
                raise
        self._finish_unreached(run_id, results)
        self.hooks.fire("run_end", run_id=run_id, results=list(results))
        return results

    def _schedule(
        self, pool: ThreadPoolExecutor, futures: dict[Future[JobResult], str], run_id: str, results: list[JobResult]
    ) -> None:
        """Submit every job that can start; skip the ones whose dependency did not succeed.

        Skipping settles a job, which can make its dependents ready (to be skipped too), so this
        repeats until a round changes nothing.
        """
        if self._stop.is_set():
            return
        progress = True
        while progress:
            progress = False
            with self._lock:
                settled = set(self._outcome) | self._unsatisfied
            running = set(futures.values())
            ready = self.graph.ready(settled, running=running)
            self._log_round(ready, running)
            for job in ready:
                blocker = self._blocker(job)
                if blocker is not None:
                    reason = f"dependency {blocker} did not succeed"
                    self._settle(JobResult.skipped(job.name, self.clock.now(), reason), run_id, results)
                    progress = True
                    continue
                with self._lock:
                    upstream = {dep: self._outputs.get(dep) for dep in job.deps}
                futures[pool.submit(self._run_job, job, run_id, upstream)] = job.name

    def _log_round(self, ready: Iterable[Job], running: set[str]) -> None:
        if log.isEnabledFor(logging.DEBUG):
            names = ", ".join(job.name for job in ready) or "-"
            log.debug("ready: %s; running: %s", names, ", ".join(sorted(running)) or "-")

    def _blocker(self, job: Job) -> str | None:
        """The first dependency of ``job`` that did not succeed (or is unknown), else None."""
        with self._lock:
            for dep in job.deps:
                if self._outcome.get(dep) is not Status.SUCCEEDED:
                    return dep
        return None

    def _settle(self, result: JobResult, run_id: str, results: list[JobResult]) -> None:
        """Book a finished, skipped or cancelled job."""
        with self._lock:
            self._outcome[result.name] = result.status
            if result.ok:
                self._outputs[result.name] = result.output
        results.append(result)
        if result.status in (Status.SKIPPED, Status.CANCELLED):
            if self.state is not None:
                self.state.set_result(result, run_id)
            self._count(f"jobs.{result.status.value}")
            self.hooks.fire("job_skip", run_id=run_id, job=self.graph.get(result.name), result=result)

    def _stop_run(self, futures: dict[Future[JobResult], str]) -> None:
        """Fail fast: cancel what has not started. Running jobs finish and are settled normally."""
        self._stop.set()
        for future in futures:
            future.cancel()

    def _finish_unreached(self, run_id: str, results: list[JobResult]) -> None:
        """Cancel the jobs that never got a result (the run stopped before they were ready)."""
        with self._lock:
            missing = [name for name in self.graph.names() if name not in self._outcome]
        for name in missing:
            self._settle(JobResult.cancelled(name, self.clock.now()), run_id, results)

    def _maybe_checkpoint(self) -> None:
        if self.state is None:
            return
        now = self.clock.monotonic()
        if now - self._last_checkpoint < self.checkpoint_interval:
            return
        self._last_checkpoint = now
        try:
            if not self.state.checkpoint():
                log.debug("state busy, checkpoint postponed")
        except OSError as exc:
            log.warning("could not checkpoint %s: %s", self.state.path, exc)

    # --- metrics (any thread) -----------------------------------------------------------------

    def _count(self, name: str) -> None:
        with self._lock:
            self.metrics.incr(name)

    def _observe(self, name: str, seconds: float) -> None:
        with self._lock:
            self.metrics.observe(name, seconds)

    # --- a job (worker thread) ----------------------------------------------------------------

    def _run_job(self, job: Job, run_id: str, upstream: dict[str, Any]) -> JobResult:
        worker = threading.current_thread().name
        policy = job.retry
        started_at = self.clock.now()
        if self.state is not None:
            self.state.mark_running(job.name, run_id)
        self._count("jobs.started")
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
                worker=worker,
                stop=self._stop,
            )
            self.hooks.fire("job_start", run_id=run_id, job=job, attempt=attempt)
            t0 = self.clock.monotonic()
            try:
                output = job.func(ctx)
            except Exception as exc:
                self._observe("job.duration", self.clock.monotonic() - t0)
                error = describe_error(exc)
                if job.retry.should_retry(attempt, exc) and not self._stop.is_set():
                    delay = policy.delay_for(attempt)
                    log.info("job %s attempt %d failed (%s), retrying in %.1fs", job.name, attempt, error, delay)
                    self.metrics.incr("job.retries")
                    self.hooks.fire("job_retry", run_id=run_id, job=job, attempt=attempt, delay=delay, error=error)
                    self.clock.sleep(delay)
                    continue
                result = JobResult(job.name, Status.FAILED, attempt, started_at, self.clock.now(), None, error, worker)
                self._finish(job, run_id, result)
                self._count("jobs.failed")
                self.hooks.fire("job_failure", run_id=run_id, job=job, result=result)
                return result
            self._observe("job.duration", self.clock.monotonic() - t0)
            result = JobResult(job.name, Status.SUCCEEDED, attempt, started_at, self.clock.now(), output, None, worker)
            self._finish(job, run_id, result)
            self._count("jobs.succeeded")
            self.hooks.fire("job_success", run_id=run_id, job=job, result=result)
            return result

    def _finish(self, job: Job, run_id: str, result: JobResult) -> None:
        """Record the result in the state before the hooks see it (see CONTRIBUTING.md)."""
        if self.state is not None:
            self.state.set_result(result, run_id)
