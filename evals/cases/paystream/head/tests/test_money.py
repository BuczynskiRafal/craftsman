import unittest

from paystream import money
from paystream.errors import InvalidAmount


class RoundHalfUpTest(unittest.TestCase):
    def test_half_away_from_zero(self):
        self.assertEqual(money.round_half_up(5, 2), 3)
        self.assertEqual(money.round_half_up(-5, 2), -3)
        self.assertEqual(money.round_half_up(7, 3), 2)
        self.assertEqual(money.round_half_up(-7, 3), -2)

    def test_exact(self):
        self.assertEqual(money.round_half_up(300, 3), 100)
        self.assertEqual(money.round_half_up(0, 7), 0)

    def test_denominator_must_be_positive(self):
        with self.assertRaises(ValueError):
            money.round_half_up(1, 0)


class ParseCentsTest(unittest.TestCase):
    def test_plain_and_decorated(self):
        self.assertEqual(money.parse_cents("12"), 1200)
        self.assertEqual(money.parse_cents("12.5"), 1250)
        self.assertEqual(money.parse_cents("0.07"), 7)
        self.assertEqual(money.parse_cents(" $1,200.00 "), 120000)

    def test_rejects_more_than_two_decimals(self):
        with self.assertRaises(InvalidAmount):
            money.parse_cents("1.005")

    def test_rejects_garbage_and_negative(self):
        for text in ("", "abc", "1.2.3", "-5", "$"):
            with self.subTest(text=text), self.assertRaises(InvalidAmount):
                money.parse_cents(text)

    def test_negative_when_allowed(self):
        self.assertEqual(money.parse_cents("-5.10", allow_negative=True), -510)

    def test_rejects_huge(self):
        with self.assertRaises(InvalidAmount):
            money.parse_cents("100000000")


class FormatTest(unittest.TestCase):
    def test_symbols_and_separators(self):
        self.assertEqual(money.format_money(123450), "$1,234.50")
        self.assertEqual(money.format_money(-300), "-$3.00")
        self.assertEqual(money.format_money(1900, "EUR"), "€19.00")
        self.assertEqual(money.format_money(100, "JPY"), "JPY 1.00")
        self.assertEqual(money.format_money(5), "$0.05")

    def test_decimal_string(self):
        self.assertEqual(money.to_decimal_string(1250), "12.50")
        self.assertEqual(money.to_decimal_string(-7), "-0.07")


class RatesTest(unittest.TestCase):
    def test_apply_rate_rounds_once(self):
        self.assertEqual(money.apply_rate(1498, 7.25), 109)
        self.assertEqual(money.apply_rate(2900, 10), 290)
        self.assertEqual(money.apply_rate(10000, 8.875), 888)

    def test_apply_rate_negative(self):
        self.assertEqual(money.apply_rate(-1000, 7.25), -73)

    def test_prorate(self):
        self.assertEqual(money.prorate(2900, 15, 31), 1403)
        self.assertEqual(money.prorate(3000, 30, 30), 3000)

    def test_from_dollars(self):
        self.assertEqual(money.from_dollars(29.0), 2900)
        self.assertEqual(money.from_dollars(2.675), 268)
        self.assertEqual(money.from_dollars("0.1"), 10)
        self.assertEqual(money.from_dollars(-3.5), -350)


class AllocateTest(unittest.TestCase):
    def test_adds_up(self):
        parts = money.allocate(1000, [1, 1, 1])
        self.assertEqual(parts, [334, 333, 333])
        self.assertEqual(sum(parts), 1000)

    def test_proportional(self):
        self.assertEqual(money.allocate(500, [2900, 499]), [427, 73])

    def test_zero_weights(self):
        self.assertEqual(money.allocate(100, [0, 0]), [100, 0])

    def test_negative_amount(self):
        self.assertEqual(money.allocate(-100, [1, 2]), [-33, -67])

    def test_rejects_negative_weight(self):
        with self.assertRaises(ValueError):
            money.allocate(100, [1, -1])


if __name__ == "__main__":
    unittest.main()
