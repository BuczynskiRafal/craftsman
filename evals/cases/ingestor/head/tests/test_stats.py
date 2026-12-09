import unittest

from ingestor.stats import PipelineStats

from .helpers import FakeClock


def numbers(n):
    for i in range(n):
        yield {"n": i}


class PipelineStatsTest(unittest.TestCase):
    def test_counts_records(self):
        stats = PipelineStats(FakeClock())
        out = list(stats.track("read", numbers(3)))
        self.assertEqual(len(out), 3)
        self.assertEqual(stats.stage("read").records_out, 3)
        self.assertEqual(stats.names(), ["read"])

    def test_is_lazy(self):
        stats = PipelineStats(FakeClock())
        stream = stats.track("read", numbers(3))
        self.assertEqual(stats.stage("read").records_out, 0)
        next(stream)
        self.assertEqual(stats.stage("read").records_out, 1)

    def test_elapsed_in_milliseconds(self):
        clock = FakeClock(step=0.25)
        stats = PipelineStats(clock)
        list(stats.track("read", numbers(2)))
        self.assertEqual(stats.stage("read").elapsed_ms, 750.0)

    def test_chained_stages(self):
        stats = PipelineStats(FakeClock())
        stream = stats.track("read", numbers(4))
        stream = stats.track("even", (r for r in stream if r["n"] % 2 == 0))
        self.assertEqual([r["n"] for r in stream], [0, 2])
        self.assertEqual([s["records_out"] for s in stats.to_list()], [4, 2])
        self.assertEqual(stats.total_errors(), 0)

    def test_format_text(self):
        stats = PipelineStats(FakeClock())
        list(stats.track("read", numbers(2)))
        self.assertIn("read", stats.format_text())
        self.assertEqual(PipelineStats().format_text(), "")


if __name__ == "__main__":
    unittest.main()
