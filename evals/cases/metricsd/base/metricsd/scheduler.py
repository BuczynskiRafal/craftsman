"""The daemon's job loop.

Each job has an interval; :meth:`Scheduler.tick` runs every job that is due at the current time
and schedules its next run one interval later. The jobs are:

``rollup``     every ``tick``: recompute the rollups of the current and the previous bucket
``retention``  every hour: apply the retention policy
``alerts``     every ``alerts.every`` (only when rules are configured): evaluate the rules
``save``       every ``save_every``: write the data file

A job that raises is logged and counted; it neither stops the other jobs nor the loop.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, TextIO

from . import persist
from .alerts.evaluator import AlertEvent, Evaluator
from .alerts.notify import Notifier
from .alerts.rules import AlertRule, load_rules
from .alerts.silences import read_silences
from .buckets import bucket_start
from .clock import Clock
from .config import Config
from .query.engine import QueryEngine
from .retention import RetentionReport
from .rollup import RollupStore, run_rollups
from .store import SeriesStore

RETENTION_EVERY = 3600.0


@dataclass
class Job:
    name: str
    every: float
    action: Callable[[float], None]
    next_due: float = 0.0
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
        sleep: Callable[[float], None] = time.sleep,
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
            Job("rollup", config.tick, self._rollup),
            Job("retention", RETENTION_EVERY, self._retention),
        ]
        if self.rules:
            self.jobs.append(Job("alerts", config.alert_every, self._alerts))
        self.jobs.append(Job("save", config.save_every, self._save))

    # --- jobs ---------------------------------------------------------------------------------

    def _rollup(self, now: float) -> None:
        widest = max(self.config.rollup_widths)
        start = bucket_start(now, widest) - widest
        run_rollups(self.store, self.rollups, self.config.rollup_widths, start, now)

    def _retention(self, now: float) -> None:
        report = self.config.retention.apply(self.store, self.rollups, now)
        self.last_retention = report
        self.log.info("retention removed %d points and %d rollup rows", report.raw_removed, report.rollups_removed)

    def _alerts(self, now: float) -> None:
        silences = []
        if self.config.silences_path:
            silences = read_silences(self.config.silences_path, warn=self.log.warning)
        events = self.evaluator.evaluate(self.rules, now, silences)
        self.last_events = events
        if self.notifier is not None:
            self.notifier.send(events)

    def _save(self, now: float) -> None:
        persist.save(self.store, self.config.data_path, saved_at=now)

    # --- loop ---------------------------------------------------------------------------------

    def job(self, name: str) -> Job:
        for job in self.jobs:
            if job.name == name:
                return job
        raise KeyError(name)

    def tick(self) -> List[str]:
        """Run the jobs that are due; returns their names."""
        now = self.clock.time()
        ran = []
        for job in self.jobs:
            if now < job.next_due:
                continue
            try:
                job.action(now)
            except Exception as exc:  # one failing job must not stop the others
                job.failures += 1
                job.last_error = str(exc) or type(exc).__name__
                self.log.error("job %s failed: %s", job.name, job.last_error)
            else:
                job.runs += 1
            job.next_due = now + job.every
            ran.append(job.name)
        return ran

    def next_due(self) -> float:
        return min(job.next_due for job in self.jobs)

    def run(self, ticks: Optional[int] = None) -> int:
        """Tick until ``ticks`` ticks have run (forever if None), sleeping until the next job is due."""
        count = 0
        while ticks is None or count < ticks:
            self.tick()
            count += 1
            if ticks is not None and count >= ticks:
                break
            now = self.clock.time()
            delay = min(self.next_due(), now + self.config.tick) - now
            self._sleep(max(delay, 0.0))
        return count
