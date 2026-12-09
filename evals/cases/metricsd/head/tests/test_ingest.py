import unittest

from metricsd.clock import ManualClock
from metricsd.ingest import Ingestor
from metricsd.model import Sample
from metricsd.store import SeriesStore
from tests.helpers import DAY, HOUR, MINUTE, SECOND, T0, key


class IngestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = SeriesStore()
        self.clock = ManualClock(T0)
        self.ingestor = Ingestor(self.store, self.clock, max_age_ms=HOUR, max_future_ms=MINUTE)

    def test_accepts_valid_samples(self) -> None:
        report = self.ingestor.ingest(
            [Sample("cpu", 0.5, T0 - 10 * SECOND, {"host": "a"}), Sample("cpu", 0.7, T0 - 5 * SECOND, {"host": "a"})]
        )
        self.assertEqual(report.accepted, 2)
        self.assertEqual(report.rejected, [])
        self.assertEqual(self.store.range(key("cpu", host="a")), [(T0 - 10 * SECOND, 0.5), (T0 - 5 * SECOND, 0.7)])

    def test_rejects_invalid_and_out_of_window(self) -> None:
        report = self.ingestor.ingest(
            [
                Sample("cpu-load", 1.0, T0),
                Sample("cpu", float("nan"), T0),
                Sample("cpu", 1.0, T0 - 2 * HOUR),
                Sample("cpu", 1.0, T0 + 2 * MINUTE),
                Sample("cpu", 1.0, T0 + 30 * SECOND),
            ]
        )
        self.assertEqual(report.accepted, 1)
        reasons = [r.reason for r in report.rejected]
        self.assertIn("sample is too old", reasons)
        self.assertIn("sample is in the future", reasons)
        self.assertEqual(len(reasons), 4)

    def test_no_max_age_accepts_old_samples(self) -> None:
        ingestor = Ingestor(self.store, self.clock)
        self.assertEqual(ingestor.ingest([Sample("cpu", 1.0, T0 - 10 * DAY)]).accepted, 1)

    def test_samples_without_timestamp_are_stamped_with_the_clock(self) -> None:
        self.clock.advance(1234)
        self.ingestor.ingest([Sample("up", 1.0)])
        self.assertEqual(self.store.range(key("up")), [(T0 + 1234, 1.0)])

    def test_default_labels_are_merged_without_overriding(self) -> None:
        ingestor = Ingestor(self.store, self.clock, default_labels={"dc": "eu", "host": "x"})
        ingestor.ingest([Sample("cpu", 1.0, T0, {"host": "a"})])
        self.assertEqual(self.store.keys(), [key("cpu", dc="eu", host="a")])

    def test_lines(self) -> None:
        report = self.ingestor.ingest_lines(
            ["# comment", f'cpu{{host="a"}} 0.5 {T0 - 30 * SECOND}', "garbage line here x", f"mem 3 {T0 - 20 * SECOND}"]
        )
        self.assertEqual(report.accepted, 2)
        self.assertEqual(len(report.rejected), 1)
        self.assertEqual(report.rejected[0].line, 3)
        self.assertIn("line 3", str(report.rejected[0]))

    def test_lines_with_seconds_timestamps(self) -> None:
        report = self.ingestor.ingest_lines([f"mem 3 {(T0 - 20 * SECOND) // 1000}"])
        self.assertEqual(report.accepted, 1)
        self.assertEqual(self.store.range(key("mem")), [(T0 - 20 * SECOND, 3.0)])

    def test_merge_reports(self) -> None:
        first = self.ingestor.ingest([Sample("cpu", 1.0, T0)])
        second = self.ingestor.ingest([Sample("cpu", float("inf"), T0)])
        first.merge(second)
        self.assertEqual((first.accepted, len(first.rejected)), (1, 1))


if __name__ == "__main__":
    unittest.main()
