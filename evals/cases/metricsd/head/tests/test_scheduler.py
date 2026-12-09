import io
import json
import logging
import os
import unittest

from metricsd import persist
from metricsd.alerts.rules import AlertRule
from metricsd.clock import ManualClock
from metricsd.config import from_dict
from metricsd.scheduler import RETENTION_EVERY_MS, Scheduler
from tests.helpers import HOUR, MINUTE, SECOND, T0, TempDirTestCase, key, make_store

CPU_A = key("cpu", host="a")
START = T0 + 10 * MINUTE
QUIET = logging.getLogger("metricsd-tests")
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False


class SchedulerTests(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.clock = ManualClock(START)
        self.store = make_store({CPU_A: [(T0 + i * 15 * SECOND, 0.5) for i in range(40)]})
        self.config = from_dict({"data": "data.json", "tick": "15s", "rollups": ["5m"], "save_every": "1m"}, self.dir)

    def scheduler(self, **kwargs) -> Scheduler:
        kwargs.setdefault("log", QUIET)
        return Scheduler(self.config, self.store, self.clock, **kwargs)

    def test_first_tick_runs_every_job(self) -> None:
        scheduler = self.scheduler()
        self.assertEqual(scheduler.tick(), ["rollup", "retention", "save"])
        self.assertEqual(persist.load(self.path("data.json")).point_count(), 40)
        self.assertEqual(scheduler.last_retention.raw_removed, 0)

    def test_jobs_run_on_their_intervals(self) -> None:
        scheduler = self.scheduler()
        scheduler.tick()
        self.clock.advance(15 * SECOND)
        self.assertEqual(scheduler.tick(), ["rollup"])
        self.clock.advance(45 * SECOND)
        self.assertEqual(scheduler.tick(), ["rollup", "save"])
        self.clock.advance(RETENTION_EVERY_MS)
        self.assertEqual(scheduler.tick(), ["rollup", "retention", "save"])
        self.assertEqual(scheduler.job("rollup").runs, 4)

    def test_rollup_covers_the_previous_bucket(self) -> None:
        scheduler = self.scheduler()
        scheduler.tick()
        rows = scheduler.rollups.rows(CPU_A, 5 * MINUTE)
        self.assertEqual([(r.start, r.count) for r in rows], [(T0 + 5 * MINUTE, 20)])

    def test_retention_uses_the_configured_policy(self) -> None:
        self.config = from_dict({"data": "data.json", "retention": {"raw": "5m"}}, self.dir)
        scheduler = self.scheduler()
        scheduler.tick()
        self.assertEqual(scheduler.last_retention.raw_removed, 20)
        self.assertEqual(self.store.first(CPU_A)[0], T0 + 5 * MINUTE)

    def test_failing_job_does_not_stop_the_others(self) -> None:
        blocker = self.write("blocker", "")
        self.config = from_dict({"data": os.path.join(blocker, "data.json")}, self.dir)
        scheduler = self.scheduler()
        self.assertEqual(scheduler.tick(), ["rollup", "retention", "save"])
        self.assertEqual(scheduler.job("save").failures, 1)
        self.assertEqual(scheduler.job("rollup").runs, 1)
        self.assertIn("cannot write", scheduler.job("save").last_error)

    def test_alerts_are_evaluated_and_sent(self) -> None:
        out = io.StringIO()
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.4, summary="busy")
        scheduler = self.scheduler(rules=[rule], notify_out=out)
        self.assertIn("alerts", scheduler.tick())
        self.assertEqual(len(scheduler.last_events), 1)
        self.assertTrue(out.getvalue().startswith('FIRING [warning] cpu_high cpu{host="a"}'))

    def test_silences_file_is_read_on_every_evaluation(self) -> None:
        silences = self.path("silences.json")
        self.config = from_dict({"data": "data.json", "alerts": {"silences": "silences.json"}}, self.dir)
        out = io.StringIO()
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.4)
        scheduler = self.scheduler(rules=[rule], notify_out=out)
        with open(silences, "w", encoding="utf-8") as handle:
            json.dump([{"matchers": '{alertname="cpu_high"}', "until": str(START + HOUR)}], handle)
        scheduler.tick()
        self.assertEqual(out.getvalue(), "")
        self.assertTrue(scheduler.last_events[0].silenced)

    def test_run_sleeps_until_the_next_job(self) -> None:
        scheduler = self.scheduler(sleep=self.clock.advance)
        self.assertEqual(scheduler.run(ticks=3), 3)
        self.assertEqual(self.clock.now_ms(), START + 30 * SECOND)
        self.assertEqual(scheduler.job("rollup").runs, 3)
        self.assertEqual(scheduler.job("save").runs, 1)

    def test_saved_at_is_milliseconds(self) -> None:
        self.scheduler().tick()
        with open(self.path("data.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["saved_at"], START)


if __name__ == "__main__":
    unittest.main()
