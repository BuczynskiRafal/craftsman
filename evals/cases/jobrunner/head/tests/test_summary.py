import unittest

from jobrunner.result import JobResult
from jobrunner.status import Status
from jobrunner.summary import RunSummary, exit_code, summarize


class SummaryTests(unittest.TestCase):
    def test_counts_and_times(self) -> None:
        results = [
            JobResult("a", Status.SUCCEEDED, 2, 10.0, 12.0, "x"),
            JobResult("b", Status.FAILED, 3, 12.0, 15.0, error="E"),
            JobResult.skipped("c", 15.0, "dep"),
        ]
        summary = summarize("r", results)
        self.assertEqual((summary.total, summary.succeeded, summary.failed, summary.skipped), (3, 1, 1, 1))
        self.assertEqual(summary.attempts, 5)
        self.assertEqual(summary.retries, 3)
        self.assertEqual(summary.duration, 5.0)
        self.assertFalse(summary.ok)
        self.assertEqual(exit_code(summary), 1)
        self.assertEqual(summary.last_job, "c")
        self.assertIsNone(summary.output)

    def test_output_is_the_last_jobs_output(self) -> None:
        results = [JobResult("a", Status.SUCCEEDED, 1, 0.0, 1.0, 1), JobResult("b", Status.SUCCEEDED, 1, 1.0, 2.0, {"rows": 3})]
        summary = summarize("r", results)
        self.assertTrue(summary.ok)
        self.assertEqual(exit_code(summary), 0)
        self.assertEqual(summary.output, {"rows": 3})

    def test_empty_run(self) -> None:
        summary = summarize("r", [])
        self.assertTrue(summary.ok)
        self.assertIsNone(summary.last_job)
        self.assertEqual(summary.duration, 0.0)

    def test_dict_round_trip(self) -> None:
        summary = summarize("r", [JobResult("a", Status.SUCCEEDED, 1, 0.0, 1.0, [1])])
        self.assertEqual(RunSummary.from_dict(summary.to_dict()), summary)
