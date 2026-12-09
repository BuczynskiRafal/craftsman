import unittest

from paystream import money
from paystream.errors import InvalidAmount


class RoundMoneyTest(unittest.TestCase):
    def test_half_up_away_from_zero(self):
        self.assertEqual(money.round_money(2.675), 2.68)
        self.assertEqual(money.round_money(0.125), 0.13)
        self.assertEqual(money.round_money(-0.125), -0.13)

    def test_whole_cents_unchanged(self):
        self.assertEqual(money.round_money(19.99), 19.99)
        self.assertEqual(money.round_money(7), 7.0)


class ParseAmountTest(unittest.TestCase):
    def test_plain_and_decorated(self):
        self.assertEqual(money.parse_amount("12"), 12.0)
        self.assertEqual(money.parse_amount("12.5"), 12.5)
        self.assertEqual(money.parse_amount(" $1,200.00 "), 1200.0)

    def test_rejects_more_than_two_decimals(self):
        with self.assertRaises(InvalidAmount):
            money.parse_amount("1.005")

    def test_rejects_garbage_and_negative(self):
        for text in ("", "abc", "1.2.3", "-5", "$"):
            with self.subTest(text=text), self.assertRaises(InvalidAmount):
                money.parse_amount(text)

    def test_negative_when_allowed(self):
        self.assertEqual(money.parse_amount("-5.10", allow_negative=True), -5.1)

    def test_rejects_huge(self):
        with self.assertRaises(InvalidAmount):
            money.parse_amount("100000000")


class FormatMoneyTest(unittest.TestCase):
    def test_symbols_and_separators(self):
        self.assertEqual(money.format_money(1234.5), "$1,234.50")
        self.assertEqual(money.format_money(-3), "-$3.00")
        self.assertEqual(money.format_money(19, "EUR"), "€19.00")
        self.assertEqual(money.format_money(1, "JPY"), "JPY 1.00")


class PercentAllocateTest(unittest.TestCase):
    def test_percent_of_rounds_once(self):
        self.assertEqual(money.percent_of(14.98, 7.25), 1.09)
        self.assertEqual(money.percent_of(29.0, 10), 2.9)

    def test_allocate_adds_up(self):
        parts = money.allocate(10.0, [1, 1, 1])
        self.assertEqual(parts, [3.34, 3.33, 3.33])
        self.assertEqual(money.sum_money(parts), 10.0)

    def test_allocate_proportional(self):
        self.assertEqual(money.allocate(5.0, [29.0, 4.99]), [4.27, 0.73])

    def test_allocate_zero_weights(self):
        self.assertEqual(money.allocate(1.0, [0, 0]), [1.0, 0.0])

    def test_allocate_negative_amount(self):
        self.assertEqual(money.allocate(-1.0, [1, 2]), [-0.33, -0.67])

    def test_sum_money_exact(self):
        self.assertEqual(money.sum_money([0.1] * 10), 1.0)


if __name__ == "__main__":
    unittest.main()
