"""The daemon's job loop.

Each job has an interval in milliseconds; :meth:`Scheduler.tick` runs every job that is due at
the current time and schedules its next run one interval later. The jobs are:

``rollup``     every ``tick``: recompute the rollups of the current and the previous bucket
``retention``  every hour: apply the retention policy
``alerts``     every ``alerts.every`` (only when rules are configured): evaluate the rules
``save``       every ``save_every``: write the data file

A job that raises is logged and counted; it neither stops the other jobs nor the loop. Between
ticks :meth:`Scheduler.run` waits with the ``sleep`` function it was given, which is called with a
number of milliseconds (``ManualClock.advance`` in tests, :func:`metricsd.clock.sleep_ms` by
default).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, TextIO

from . import persist
from .alerts.evaluator import AlertEvent, Evaluator
from .alerts.notify import Notifier
from .alerts.rules import AlertRule, load_rules
from .alerts.silences import read_silences
from .buckets import bucket_start
from .clock import Clock, sleep_ms
from .config import Config
from .query.engine import QueryEngine
from .retention import RetentionReport
from .rollup import RollupStore, run_rollups
from .store import SeriesStore

RETENTION_EVERY_MS = 60 * 60 * 1000


@dataclass
class Job:
    name: str
    every_ms: int
    action: Callable[[int], None]
    next_due: int = 0
    runs: int = 0
    failures: int = 0
    last_error: Optional[str] = None


class Scheduler:
    def __init__(
        self,
        config: Config,
        store: SeriesStore,
        clock: Clock,
        *,
        rollups: Optional[RollupStore] = None,
        rules: Optional[Sequence[AlertRule]] = None,
        sleep: Callable[[int], None] = sleep_ms,
        notify_out: Optional[TextIO] = None,
        log: Optional[logging.Logger] = None,
    ) -> None:
        self.config = config
        self.store = store
        self.clock = clock
        self.rollups = rollups if rollups is not None else RollupStore()
        if rules is None:
            rules = load_rules(config.rules_path) if config.rules_path else []
        self.rules = list(rules)
        self.evaluator = Evaluator(QueryEngine(store))
        self.notifier = Notifier(notify_out) if notify_out is not None else None
        self.log = log if log is not None else logging.getLogger("metricsd")
        self._sleep = sleep
        self.last_retention: Optional[RetentionReport] = None
        self.last_events: List[AlertEvent] = []
        self.jobs = [
            Job("rollup", config.tick_ms, self._rollup),
            Job("retention", RETENTION_EVERY_MS, self._retention),
        ]
        if self.rules:
            self.jobs.append(Job("alerts", config.alert_every_ms, self._alerts))
        self.jobs.append(Job("save", config.save_every_ms, self._save))

    # --- jobs ---------------------------------------------------------------------------------

    def _rollup(self, now_ms: int) -> None:
        widest = max(self.config.rollup_widths_ms)
        start_ms = bucket_start(now_ms, widest) - widest
        run_rollups(self.store, self.rollups, self.config.rollup_widths_ms, start_ms, now_ms)

    def _retention(self, now_ms: int) -> None:
        report = self.config.retention.apply(self.store, self.rollups, now_ms)
        self.last_retention = report
        self.log.info("retention removed %d points and %d rollup rows", report.raw_removed, report.rollups_removed)

    def _alerts(self, now_ms: int) -> None:
        silences = []
        if self.config.silences_path:
            silences = read_silences(self.config.silences_path, warn=self.log.warning)
        events = self.evaluator.evaluate(self.rules, now_ms, silences)
        self.last_events = events
        if self.notifier is not None:
            self.notifier.send(events)

    def _save(self, now_ms: int) -> None:
        persist.save(self.store, self.config.data_path, saved_at=now_ms)

    # --- loop ---------------------------------------------------------------------------------

    def job(self, name: str) -> Job:
        for job in self.jobs:
            if job.name == name:
                return job
        raise KeyError(name)

    def tick(self) -> List[str]:
        """Run the jobs that are due; returns their names."""
        now_ms = self.clock.now_ms()
        started = self.clock.time()
        ran = []
        for job in self.jobs:
            if now_ms < job.next_due:
                continue
            try:
                job.action(now_ms)
            except Exception as exc:  # one failing job must not stop the others
                job.failures += 1
                job.last_error = str(exc) or type(exc).__name__
                self.log.error("job %s failed: %s", job.name, job.last_error)
            else:
                job.runs += 1
            job.next_due = now_ms + job.every_ms
            ran.append(job.name)
        self.log.debug("tick ran %s in %.3fs", ", ".join(ran) or "nothing", self.clock.time() - started)
        return ran

    def next_due(self) -> int:
        return min(job.next_due for job in self.jobs)

    def run(self, ticks: Optional[int] = None) -> int:
        """Tick until ``ticks`` ticks have run (forever if None), sleeping until the next job is due."""
        count = 0
        while ticks is None or count < ticks:
            self.tick()
            count += 1
            if ticks is not None and count >= ticks:
                break
            now_ms = self.clock.now_ms()
            delay = min(self.next_due(), now_ms + self.config.tick_ms) - now_ms
            self._sleep(max(delay, 0))
        return count
