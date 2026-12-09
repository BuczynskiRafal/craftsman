import unittest

from metricsd import stats
from metricsd.errors import QueryError
from tests.helpers import T0


def pts(*values: float) -> list:
    return [(T0 + i, v) for i, v in enumerate(values)]


class StatsTests(unittest.TestCase):
    def test_quantile_interpolates(self) -> None:
        self.assertEqual(stats.quantile(pts(1, 2, 3, 4), 0.5), 2.5)
        self.assertEqual(stats.quantile(pts(5, 1, 3), 0.0), 1)
        self.assertEqual(stats.quantile(pts(5, 1, 3), 1.0), 5)
        self.assertAlmostEqual(stats.quantile(pts(10, 20, 30, 40, 50), 0.9), 46.0)

    def test_quantile_bounds(self) -> None:
        with self.assertRaises(QueryError):
            stats.quantile(pts(1), 1.5)
        self.assertIsNone(stats.quantile([], 0.5))

    def test_median_and_spread(self) -> None:
        self.assertEqual(stats.median(pts(9, 1, 5)), 5)
        self.assertEqual(stats.spread(pts(9, 1, 5)), 8)
        self.assertIsNone(stats.spread([]))

    def test_sorts_in_place(self) -> None:
        points = pts(3, 1, 2)
        stats.median(points)
        self.assertEqual([v for _, v in points], [1, 2, 3])

    def test_stddev(self) -> None:
        self.assertEqual(stats.stddev(pts(2, 4, 4, 4, 5, 5, 7, 9)), 2.0)
        self.assertIsNone(stats.stddev([]))


if __name__ == "__main__":
    unittest.main()
