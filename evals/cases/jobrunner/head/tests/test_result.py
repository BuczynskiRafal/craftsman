import unittest

from jobrunner.result import JobResult, describe_error
from jobrunner.status import Status, is_active, is_terminal, parse_status


class ResultTests(unittest.TestCase):
    def test_round_trip_with_worker(self) -> None:
        result = JobResult("a", Status.SUCCEEDED, 2, 1.0, 3.5, {"x": 1}, None, "jobrunner_2")
        again = JobResult.from_dict(result.to_dict())
        self.assertEqual(again, result)
        self.assertEqual(again.duration, 2.5)
        self.assertTrue(again.ran)

    def test_records_without_worker_still_load(self) -> None:
        data = {"name": "a", "status": "failed", "attempts": 1, "started_at": 0.0, "finished_at": 1.0, "error": "E"}
        result = JobResult.from_dict(data)
        self.assertIsNone(result.worker)
        self.assertIs(result.status, Status.FAILED)

    def test_skipped_and_cancelled(self) -> None:
        skipped = JobResult.skipped("a", 5.0, "dep")
        cancelled = JobResult.cancelled("b", 6.0)
        self.assertEqual((skipped.duration, skipped.ran, skipped.error), (0.0, False, "dep"))
        self.assertEqual(cancelled.error, "run stopped")

    def test_describe_error(self) -> None:
        self.assertEqual(describe_error(ValueError("bad\nmore")), "ValueError: bad")
        self.assertEqual(describe_error(KeyError()), "KeyError")

    def test_statuses(self) -> None:
        self.assertIs(parse_status(" Running "), Status.RUNNING)
        self.assertTrue(is_active(Status.RUNNING))
        self.assertFalse(is_terminal(Status.RUNNING))
        self.assertTrue(is_terminal(Status.CANCELLED))
        with self.assertRaises(ValueError):
            parse_status("done")
