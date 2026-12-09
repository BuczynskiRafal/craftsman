from jobrunner.history import flaky_jobs, job_results, job_stats
from jobrunner.result import JobResult
from jobrunner.status import Status
from jobrunner.store import ResultStore
from tests.helpers import TempDirCase


class HistoryTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.store = ResultStore(self.tmp / "runs")
        runs = [
            ("20240101T000000-aaaa", [("a", Status.SUCCEEDED, 1, 2.0), ("b", Status.SUCCEEDED, 1, 1.0)]),
            ("20240102T000000-bbbb", [("a", Status.FAILED, 2, 4.0), ("b", Status.SUCCEEDED, 1, 1.0)]),
            ("20240103T000000-cccc", [("a", Status.SUCCEEDED, 1, 3.0), ("b", Status.SKIPPED, 0, 0.0)]),
        ]
        for run_id, items in runs:
            self.store.save_run(run_id, [JobResult(n, s, t, 0.0, d) for n, s, t, d in items])

    def test_job_results_oldest_first_with_limit(self) -> None:
        rows = job_results(self.store, "a", limit=2)
        self.assertEqual([run_id[:8] for run_id, _ in rows], ["20240102", "20240103"])

    def test_stats(self) -> None:
        stats = job_stats(self.store, "a")
        self.assertEqual((stats.runs, stats.succeeded, stats.failed, stats.retried), (3, 2, 1, 1))
        self.assertAlmostEqual(stats.mean_duration, 3.0)
        self.assertAlmostEqual(stats.success_rate, 2 / 3)
        b = job_stats(self.store, "b")
        self.assertEqual((b.runs, b.succeeded), (3, 2))

    def test_flaky(self) -> None:
        self.assertEqual([s.name for s in flaky_jobs(self.store, ["a", "b", "c"])], ["a"])
