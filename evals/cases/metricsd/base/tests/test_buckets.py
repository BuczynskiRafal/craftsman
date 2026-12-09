import unittest

from metricsd.buckets import bucket_end, bucket_start, bucket_starts, covering_range, split_into_buckets
from tests.helpers import T0


class BucketTests(unittest.TestCase):
    def test_start_and_end(self) -> None:
        self.assertEqual(bucket_start(T0 + 299, 300), T0)
        self.assertEqual(bucket_start(T0 + 300, 300), T0 + 300)
        self.assertEqual(bucket_end(T0 + 1, 300), T0 + 300)

    def test_before_the_epoch(self) -> None:
        self.assertEqual(bucket_start(-1, 60), -60)
        self.assertEqual(bucket_start(-60, 60), -60)

    def test_width_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            bucket_start(T0, 0)

    def test_starts(self) -> None:
        self.assertEqual(bucket_starts(T0 + 10, T0 + 610, 300), [T0, T0 + 300, T0 + 600])
        self.assertEqual(bucket_starts(T0, T0 + 600, 300), [T0, T0 + 300])
        self.assertEqual(bucket_starts(T0, T0, 300), [])

    def test_split(self) -> None:
        points = [(T0 + 10, 1.0), (T0 + 100, 2.0), (T0 + 310, 3.0), (T0 + 620, 4.0), (T0 + 640, 5.0)]
        self.assertEqual(
            split_into_buckets(points, 300),
            [(T0, [1.0, 2.0]), (T0 + 300, [3.0]), (T0 + 600, [4.0, 5.0])],
        )

    def test_split_skips_empty_buckets(self) -> None:
        points = [(T0 + 5, 1.0), (T0 + 3605, 2.0)]
        self.assertEqual(split_into_buckets(points, 300), [(T0, [1.0]), (T0 + 3600, [2.0])])

    def test_split_nothing(self) -> None:
        self.assertEqual(split_into_buckets([], 60), [])

    def test_covering_range(self) -> None:
        self.assertEqual(covering_range(T0 + 10, T0 + 400, [300]), (T0, T0 + 600))
        self.assertEqual(covering_range(T0 + 10, T0 + 400, [300, 3600]), (T0, T0 + 3600))
        self.assertEqual(covering_range(T0, T0 + 600, [300]), (T0, T0 + 600))


if __name__ == "__main__":
    unittest.main()
