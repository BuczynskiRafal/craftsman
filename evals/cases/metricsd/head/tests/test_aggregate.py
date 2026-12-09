import unittest

from metricsd.aggregate import AGGREGATIONS, aggregate, get_aggregation
from metricsd.errors import ValidationError


class AggregateTests(unittest.TestCase):
    VALUES = [3.0, 1.0, 2.0]

    def test_each(self) -> None:
        expected = {"avg": 2.0, "sum": 6.0, "min": 1.0, "max": 3.0, "count": 3.0, "first": 3.0, "last": 2.0}
        self.assertEqual(set(expected), set(AGGREGATIONS))
        for name, value in expected.items():
            with self.subTest(name=name):
                self.assertEqual(aggregate(name, self.VALUES), value)

    def test_unknown(self) -> None:
        with self.assertRaisesRegex(ValidationError, "unknown aggregation"):
            get_aggregation("p99")

    def test_empty(self) -> None:
        with self.assertRaises(ValueError):
            aggregate("avg", [])


if __name__ == "__main__":
    unittest.main()
