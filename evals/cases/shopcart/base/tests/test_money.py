import unittest
from decimal import Decimal

from shopcart.errors import ValidationError
from shopcart.money import allocate, format_cents, parse_percent, percent_of, to_cents


class ToCentsTest(unittest.TestCase):
    def test_parses_amounts(self):
        self.assertEqual(to_cents("12.34"), 1234)
        self.assertEqual(to_cents("5"), 500)
        self.assertEqual(to_cents(7), 700)
        self.assertEqual(to_cents(" 0.10 "), 10)

    def test_rejects_bad_input(self):
        for bad in ("abc", "1.234", "nan", True, ""):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                to_cents(bad)


class FormatTest(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_cents(1234), "12.34")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(-120), "-1.20")
        self.assertEqual(format_cents(0), "0.00")


class PercentTest(unittest.TestCase):
    def test_rounds_half_up(self):
        self.assertEqual(percent_of(1050, 10), 105)
        self.assertEqual(percent_of(5, 10), 1)  # 0.5 -> 1
        self.assertEqual(percent_of(4, 10), 0)
        self.assertEqual(percent_of(999, Decimal("7.25")), 72)

    def test_parse_percent(self):
        self.assertEqual(parse_percent("12.5"), Decimal("12.5"))
        self.assertEqual(parse_percent(0), Decimal("0"))
        with self.assertRaises(ValidationError):
            parse_percent("101")
        with self.assertRaises(ValidationError):
            parse_percent("-1")


class AllocateTest(unittest.TestCase):
    def test_parts_sum_to_total(self):
        parts = allocate(100, [1, 1, 1])
        self.assertEqual(sum(parts), 100)
        self.assertEqual(parts, [34, 33, 33])

    def test_proportional(self):
        self.assertEqual(allocate(500, [1200, 3400]), [130, 370])

    def test_zero_weights(self):
        self.assertEqual(allocate(0, [0, 0]), [0, 0])
        with self.assertRaises(ValueError):
            allocate(5, [0, 0])
        self.assertEqual(allocate(5, []), [])


if __name__ == "__main__":
    unittest.main()
