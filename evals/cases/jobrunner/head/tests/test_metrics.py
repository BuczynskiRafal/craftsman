import unittest

from jobrunner.hooks import HookManager
from jobrunner.metrics import ErrorCounter, Metrics, format_metrics
from jobrunner.result import JobResult
from jobrunner.status import Status


class MetricsTests(unittest.TestCase):
    def test_counters_and_timers(self) -> None:
        m = Metrics()
        m.incr("jobs.started")
        m.incr("jobs.started", 2)
        m.observe("job.duration", 1.0)
        m.observe("job.duration", 3.0)
        self.assertEqual(m.counter("jobs.started"), 3)
        self.assertEqual(m.counter("nothing"), 0)
        stats = m.timer("job.duration")
        self.assertEqual((stats.count, stats.total, stats.minimum, stats.maximum, stats.mean), (2, 4.0, 1.0, 3.0, 2.0))
        self.assertEqual(m.timer("none").mean, 0.0)

    def test_snapshot_and_format(self) -> None:
        m = Metrics()
        m.incr("b")
        m.incr("a")
        m.observe("t", 0.5)
        snap = m.snapshot()
        self.assertEqual(list(snap["counters"]), ["a", "b"])
        self.assertEqual(snap["timers"]["t"]["mean"], 0.5)
        self.assertIn("t: n=1 mean=0.500s max=0.500s", format_metrics(snap))

    def test_merge(self) -> None:
        a, b = Metrics(), Metrics()
        a.incr("x")
        b.incr("x", 4)
        b.observe("t", 2.0)
        a.merge(b)
        self.assertEqual(a.counter("x"), 5)
        self.assertEqual(a.timer("t").count, 1)

    def test_error_counter(self) -> None:
        m, hooks = Metrics(), HookManager()
        counter = ErrorCounter(m)
        counter.install(hooks)
        hooks.fire("job_retry", run_id="r", job=None, attempt=1, delay=1.0, error="TimeoutError: slow")
        failed = JobResult("a", Status.FAILED, 2, 0.0, 1.0, None, "TimeoutError: slow")
        hooks.fire("job_failure", run_id="r", job=None, result=failed)
        hooks.fire("job_failure", run_id="r", job=None, result=JobResult("b", Status.FAILED, 1, 0.0, 1.0, None, "ValueError"))
        self.assertEqual(m.snapshot()["counters"], {"errors.TimeoutError": 2, "errors.ValueError": 1})
        counter.uninstall(hooks)
        hooks.fire("job_retry", run_id="r", job=None, attempt=1, delay=1.0, error="KeyError: x")
        self.assertEqual(m.counter("errors.KeyError"), 0)
