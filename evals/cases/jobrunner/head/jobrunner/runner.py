"""The runner ties a run together: selection, lock, executor, state, store and summary.

    runner = Runner(graph, config)
    outcome = runner.run(tags=["nightly"], resume=True, workers=8)
    print(outcome.summary.ok)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from jobrunner import plan as planning
from jobrunner import selection
from jobrunner.clock import Clock, SystemClock
from jobrunner.config import Config
from jobrunner.executor import Executor
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.lock import RunLock
from jobrunner.metrics import ErrorCounter, Metrics
from jobrunner.result import JobResult
from jobrunner.state import StateFile
from jobrunner.status import Status
from jobrunner.store import ResultStore
from jobrunner.summary import RunSummary, summarize
from jobrunner.timeutil import new_run_id


@dataclass
class RunOutcome:
    run_id: str
    results: list[JobResult]
    summary: RunSummary
    metrics: dict[str, Any] = field(default_factory=dict)
    resumed: list[str] = field(default_factory=list)
    workers: int = 1
    interrupted: list[str] = field(default_factory=list)


class Runner:
    def __init__(
        self,
        graph: Graph,
        config: Config,
        clock: Clock | None = None,
        hooks: HookManager | None = None,
    ) -> None:
        self.graph = graph
        self.config = config
        self.clock = clock if clock is not None else SystemClock()
        self.hooks = hooks if hooks is not None else HookManager(strict=config.strict_hooks)
        self.store = ResultStore(config.store_dir)

    def load_state(self) -> StateFile:
        return StateFile.load(self.config.state_path)

    def _prepare(
        self, state: StateFile, names: Iterable[str], tags: Iterable[str], with_deps: bool, resume: bool
    ) -> tuple[Graph, set[str], list[str]]:
        """The subgraph to run, the satisfied outside dependencies, and the resumed (left out) jobs.

        Jobs that a checkpoint shows as running (the previous run was interrupted) are never left
        out: they run again.
        """
        chosen = selection.select(self.graph, names, tags, with_deps=with_deps)
        resumed: list[str] = []
        if resume:
            done = state.succeeded()
            resumed = [name for name in chosen if name in done]
            chosen = [name for name in chosen if name not in done]
        sub = self.graph.subgraph(chosen)
        sub.validate(allow_external=True)
        satisfied = {dep for dep in sub.external_deps() if state.status(dep) is Status.SUCCEEDED}
        return sub, satisfied, resumed

    def _workers(self, workers: int | None) -> int:
        """``workers`` if given, else the configured number (at least 1)."""
        return max(1, workers if workers is not None else self.config.workers)

    def plan(
        self, names: Iterable[str] = (), tags: Iterable[str] = (), with_deps: bool = True, resume: bool = False
    ) -> list[planning.Wave]:
        state = self.load_state()
        sub, satisfied, _ = self._prepare(state, names, tags, with_deps, resume)
        return planning.build_plan(sub, done=satisfied)

    def run(
        self,
        names: Iterable[str] = (),
        tags: Iterable[str] = (),
        with_deps: bool = True,
        resume: bool = False,
        fail_fast: bool | None = None,
        workers: int | None = None,
    ) -> RunOutcome:
        fail_fast = self.config.fail_fast if fail_fast is None else fail_fast
        with RunLock(self.config.lock_path, self.clock, self.config.lock_stale_after):
            state = self.load_state()
            interrupted = sorted(state.running()) if state.in_progress else []
            sub, satisfied, resumed = self._prepare(state, names, tags, with_deps, resume)
            run_id = new_run_id(self.clock)
            state.begin_run(run_id)
            metrics = Metrics()
            errors = ErrorCounter(metrics)
            errors.install(self.hooks)
            count = min(self._workers(workers), max(len(sub), 1))
            executor = Executor(
                sub,
                hooks=self.hooks,
                metrics=metrics,
                state=state,
                clock=self.clock,
                workers=count,
                fail_fast=fail_fast,
                checkpoint_interval=self.config.checkpoint_interval,
            )
            try:
                results = executor.run(run_id, satisfied)
            finally:
                errors.uninstall(self.hooks)
                state.end_run()
                state.save()
            summary = summarize(run_id, results)
            self.store.save_run(run_id, results, summary.to_dict(), metrics.snapshot())
            if self.config.keep_runs:
                self.store.prune(self.config.keep_runs)
        return RunOutcome(run_id, results, summary, metrics.snapshot(), resumed, count, interrupted)
