import unittest

from metricsd.errors import QueryError
from metricsd.query import functions
from tests.helpers import SECOND, T0


def pts(*values: float, step: int = 10 * SECOND) -> list:
    return [(T0 + i * step, v) for i, v in enumerate(values)]


class FunctionTests(unittest.TestCase):
    def test_simple_aggregations(self) -> None:
        points = pts(1, 4, 2)
        self.assertEqual(functions.apply("avg", points), 7 / 3)
        self.assertEqual(functions.apply("sum", points), 7)
        self.assertEqual(functions.apply("min", points), 1)
        self.assertEqual(functions.apply("max", points), 4)
        self.assertEqual(functions.apply("count", points), 3)
        self.assertEqual(functions.apply("first", points), 1)
        self.assertEqual(functions.apply("last", points), 2)

    def test_empty_window(self) -> None:
        for name in ("avg", "sum", "min", "max", "first", "last", "delta", "rate", "median"):
            with self.subTest(name=name):
                self.assertIsNone(functions.apply(name, []))
        self.assertEqual(functions.apply("count", []), 0)

    def test_delta_and_increase(self) -> None:
        self.assertEqual(functions.apply("delta", pts(5, 3, 8)), 3)
        self.assertEqual(functions.apply("increase", pts(5, 3, 8)), 3 + 5)
        self.assertIsNone(functions.apply("increase", pts(5)))

    def test_rate_is_per_second(self) -> None:
        self.assertEqual(functions.apply("rate", pts(0, 50, 100, step=10 * SECOND)), 5.0)
        self.assertEqual(functions.apply("rate", pts(0, 1, step=250)), 4.0)

    def test_rate_needs_elapsed_time(self) -> None:
        self.assertIsNone(functions.apply("rate", [(T0, 1.0), (T0, 2.0)]))

    def test_quantile_and_median(self) -> None:
        self.assertEqual(functions.apply("quantile", pts(1, 2, 3, 4, 5), [0.25]), 2)
        self.assertEqual(functions.apply("median", pts(7, 1, 3)), 3)

    def test_arity(self) -> None:
        with self.assertRaises(QueryError):
            functions.apply("avg", pts(1), [0.5])
        with self.assertRaises(QueryError):
            functions.apply("nope", pts(1))


if __name__ == "__main__":
    unittest.main()
