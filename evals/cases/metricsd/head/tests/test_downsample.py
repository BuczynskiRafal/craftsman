import unittest

from metricsd.downsample import downsample, downsample_points
from metricsd.errors import ValidationError
from tests.helpers import HOUR, MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")
FIVE_MIN = 5 * MINUTE


def minutes(*offsets_and_values):
    return [(T0 + int(offset * MINUTE), value) for offset, value in offsets_and_values]


class DownsamplePointsTests(unittest.TestCase):
    def test_one_point_per_bucket_at_the_bucket_start(self) -> None:
        points = minutes((0.5, 1.0), (2, 3.0), (6, 10.0), (7.5, 20.0), (21, 5.0))
        self.assertEqual(
            downsample_points(points, FIVE_MIN),
            [(T0, 2.0), (T0 + FIVE_MIN, 15.0), (T0 + 4 * FIVE_MIN, 5.0)],
        )

    def test_aggregations(self) -> None:
        points = minutes((1, 4.0), (2, 1.0), (3, 7.0))
        self.assertEqual(downsample_points(points, FIVE_MIN, "max"), [(T0, 7.0)])
        self.assertEqual(downsample_points(points, FIVE_MIN, "count"), [(T0, 3.0)])
        self.assertEqual(downsample_points(points, FIVE_MIN, "last"), [(T0, 7.0)])

    def test_unknown_aggregation(self) -> None:
        with self.assertRaises(ValidationError):
            downsample_points(minutes((1, 1.0)), FIVE_MIN, "p99")


class DownsampleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = make_store(
            {
                CPU_A: [(T0 + 20 * SECOND + i * 30 * SECOND, float(i)) for i in range(40)],
                CPU_B: minutes((1, 1.0), (19, 2.0)),
            }
        )

    def test_whole_buckets_before_the_cutoff(self) -> None:
        report = downsample(self.store, T0 + 12 * MINUTE, FIVE_MIN)
        self.assertEqual(report.cutoff, T0 + 2 * FIVE_MIN)
        self.assertEqual(
            self.store.range(CPU_A, None, T0 + 2 * FIVE_MIN), [(T0, 4.5), (T0 + FIVE_MIN, 14.5)]
        )
        self.assertEqual(len(self.store.range(CPU_A, T0 + 2 * FIVE_MIN)), 20)
        self.assertEqual(self.store.range(CPU_B), minutes((0, 1.0), (19, 2.0)))
        self.assertEqual((report.series, report.points_before, report.points_after), (2, 21, 3))
        self.assertEqual(report.removed, 18)

    def test_dry_run(self) -> None:
        before = self.store.dump()
        report = downsample(self.store, T0 + 12 * MINUTE, FIVE_MIN, dry_run=True)
        self.assertEqual((report.series, report.points_before, report.points_after), (2, 21, 3))
        self.assertEqual(self.store.dump(), before)

    def test_only_selected_keys(self) -> None:
        report = downsample(self.store, T0 + HOUR, FIVE_MIN, "max", keys=[CPU_B])
        self.assertEqual(report.series, 1)
        self.assertEqual(self.store.range(CPU_B), [(T0, 1.0), (T0 + 3 * FIVE_MIN, 2.0)])
        self.assertEqual(self.store.point_count(), 42)

    def test_nothing_older_than_the_cutoff(self) -> None:
        report = downsample(self.store, T0 + 4 * MINUTE, FIVE_MIN)
        self.assertEqual((report.series, report.points_before), (0, 0))
        self.assertEqual(self.store.point_count(), 42)

    def test_bad_width(self) -> None:
        with self.assertRaises(ValueError):
            downsample(self.store, T0, 0)


if __name__ == "__main__":
    unittest.main()
