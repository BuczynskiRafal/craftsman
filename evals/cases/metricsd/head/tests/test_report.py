import unittest

from metricsd.report import render, summarize
from metricsd.timeutil import format_timestamp
from tests.helpers import HOUR, MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
MEM = key("mem")


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = make_store({CPU_A: [(T0, 0.5), (T0 + MINUTE, 0.75)], MEM: [(T0 + 30 * SECOND, 1024.0)]})

    def test_summarize(self) -> None:
        summaries = summarize(self.store)
        self.assertEqual([(s.key, s.points, s.first_ts, s.last_ts) for s in summaries],
                         [(CPU_A, 2, T0, T0 + MINUTE), (MEM, 1, T0 + 30 * SECOND, T0 + 30 * SECOND)])
        self.assertEqual([s.key for s in summarize(self.store, "mem")], [MEM])

    def test_render(self) -> None:
        text = render(summarize(self.store), T0 + HOUR + MINUTE)
        lines = text.splitlines()
        self.assertEqual(lines[0].split(), ["series", "points", "first", "last", "age", "value"])
        self.assertIn(format_timestamp(T0), lines[1])
        self.assertIn(format_timestamp(T0 + MINUTE), lines[1])
        self.assertIn("2023-11-14T22:01:00Z", lines[1])
        self.assertIn(" 1h ", lines[1])
        self.assertTrue(lines[1].endswith("0.75"))
        self.assertIn("1h30s", lines[2])
        self.assertEqual(lines[-1], "2 series, 3 points")

    def test_age_is_never_negative(self) -> None:
        text = render(summarize(self.store, "mem"), T0)
        self.assertIn(" 0s ", text)


if __name__ == "__main__":
    unittest.main()
