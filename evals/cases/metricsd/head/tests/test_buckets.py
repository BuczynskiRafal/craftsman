import unittest

from metricsd.buckets import bucket_end, bucket_start, bucket_starts, covering_range, split_into_buckets
from tests.helpers import HOUR, MINUTE, SECOND, T0

FIVE_MIN = 5 * MINUTE


class BucketTests(unittest.TestCase):
    def test_start_and_end(self) -> None:
        self.assertEqual(bucket_start(T0 + FIVE_MIN - 1, FIVE_MIN), T0)
        self.assertEqual(bucket_start(T0 + FIVE_MIN, FIVE_MIN), T0 + FIVE_MIN)
        self.assertEqual(bucket_end(T0 + 1, FIVE_MIN), T0 + FIVE_MIN)

    def test_before_the_epoch(self) -> None:
        self.assertEqual(bucket_start(-1, MINUTE), -MINUTE)
        self.assertEqual(bucket_start(-MINUTE, MINUTE), -MINUTE)

    def test_width_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            bucket_start(T0, 0)

    def test_starts(self) -> None:
        self.assertEqual(
            bucket_starts(T0 + 10 * SECOND, T0 + 610 * SECOND, FIVE_MIN), [T0, T0 + FIVE_MIN, T0 + 2 * FIVE_MIN]
        )
        self.assertEqual(bucket_starts(T0, T0 + 2 * FIVE_MIN, FIVE_MIN), [T0, T0 + FIVE_MIN])
        self.assertEqual(bucket_starts(T0, T0, FIVE_MIN), [])

    def test_split(self) -> None:
        points = [
            (T0 + 10 * SECOND, 1.0),
            (T0 + 100 * SECOND, 2.0),
            (T0 + 310 * SECOND, 3.0),
            (T0 + 620 * SECOND, 4.0),
            (T0 + 640 * SECOND, 5.0),
        ]
        self.assertEqual(
            split_into_buckets(points, FIVE_MIN),
            [(T0, [1.0, 2.0]), (T0 + FIVE_MIN, [3.0]), (T0 + 2 * FIVE_MIN, [4.0, 5.0])],
        )

    def test_split_skips_empty_buckets(self) -> None:
        points = [(T0 + 5 * SECOND, 1.0), (T0 + HOUR + 5 * SECOND, 2.0)]
        self.assertEqual(split_into_buckets(points, FIVE_MIN), [(T0, [1.0]), (T0 + HOUR, [2.0])])

    def test_split_first_point_on_a_boundary(self) -> None:
        points = [(T0, 1.0), (T0 + 30 * SECOND, 2.0)]
        self.assertEqual(split_into_buckets(points, FIVE_MIN), [(T0, [1.0, 2.0])])

    def test_split_nothing(self) -> None:
        self.assertEqual(split_into_buckets([], MINUTE), [])

    def test_covering_range(self) -> None:
        self.assertEqual(covering_range(T0 + 10 * SECOND, T0 + 400 * SECOND, [FIVE_MIN]), (T0, T0 + 2 * FIVE_MIN))
        self.assertEqual(covering_range(T0 + 10 * SECOND, T0 + 400 * SECOND, [FIVE_MIN, HOUR]), (T0, T0 + HOUR))
        self.assertEqual(covering_range(T0, T0 + 2 * FIVE_MIN, [FIVE_MIN]), (T0, T0 + 2 * FIVE_MIN))


if __name__ == "__main__":
    unittest.main()
