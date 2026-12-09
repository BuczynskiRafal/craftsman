import unittest
from fractions import Fraction

from billing import CurrencyMismatch, Money, ValidationError, allocate, percent_of, round_half_even
from billing.money import format_cents


class RoundingTests(unittest.TestCase):
    def test_half_to_even(self) -> None:
        self.assertEqual(round_half_even(5, 2), 2)
        self.assertEqual(round_half_even(7, 2), 4)
        self.assertEqual(round_half_even(-5, 2), -2)
        self.assertEqual(round_half_even(-7, 2), -4)
        self.assertEqual(round_half_even(10, 3), 3)
        self.assertEqual(round_half_even(11, 3), 4)
        self.assertEqual(round_half_even(5, -2), -2)

    def test_percent_of_uses_bankers_rounding(self) -> None:
        self.assertEqual(percent_of(1999, 500), 100)   # 99.95 -> 100
        self.assertEqual(percent_of(50, 5000), 25)
        self.assertEqual(percent_of(1, 5000), 0)       # 0.5 -> 0
        self.assertEqual(percent_of(3, 5000), 2)       # 1.5 -> 2
        self.assertEqual(percent_of(9999, 2300), 2300)  # 2299.77

    def test_zero_division(self) -> None:
        with self.assertRaises(ZeroDivisionError):
            round_half_even(1, 0)


class AllocateTests(unittest.TestCase):
    def test_parts_sum_and_stay_within_a_cent(self) -> None:
        weights = [9999, 2300, 1999, 100, 4999, 400]
        for total in (1, 7, 99, 1000, 7001, 19796, 19797):
            parts = allocate(total, weights)
            self.assertEqual(sum(parts), total)
            for part, weight in zip(parts, weights):
                exact = Fraction(total * weight, sum(weights))
                self.assertLess(abs(part - exact), 1)

    def test_ties_go_to_earlier_parts(self) -> None:
        self.assertEqual(allocate(1, [1, 1, 1]), [1, 0, 0])
        self.assertEqual(allocate(2, [1, 1, 1]), [1, 1, 0])
        self.assertEqual(allocate(100, [1, 1, 1]), [34, 33, 33])

    def test_zero_weights_get_nothing(self) -> None:
        self.assertEqual(allocate(5, [0, 3, 0, 2]), [0, 3, 0, 2])
        self.assertEqual(allocate(0, [0, 0]), [0, 0])
        with self.assertRaises(ValidationError):
            allocate(1, [0, 0])

    def test_negative_total(self) -> None:
        self.assertEqual(allocate(-100, [1, 1, 1]), [-34, -33, -33])

    def test_allocating_against_outstanding_clears_every_part(self) -> None:
        original = [4999, 1150, 2500, 125, 333]
        outstanding = list(original)
        for piece in (3000, 3000):
            parts = allocate(piece, outstanding)
            outstanding = [o - p for o, p in zip(outstanding, parts)]
        last = allocate(sum(outstanding), outstanding)
        self.assertEqual([o - p for o, p in zip(outstanding, last)], [0] * 5)
        # against the original weights the same pieces leave one-cent residues behind
        taken = [sum(col) for col in zip(*(allocate(p, original) for p in (3000, 3000, sum(original) - 6000)))]
        self.assertNotEqual(taken, original)

    def test_rejects_bad_input(self) -> None:
        with self.assertRaises(ValidationError):
            allocate(10, [])
        with self.assertRaises(ValidationError):
            allocate(10, [1, -1])
        with self.assertRaises(ValidationError):
            allocate(1.5, [1])  # type: ignore[arg-type]
        with self.assertRaises(ValidationError):
            allocate(True, [1])  # type: ignore[arg-type]


class MoneyTests(unittest.TestCase):
    def test_arithmetic(self) -> None:
        a = Money(1050, "usd")
        self.assertEqual(a.currency, "USD")
        self.assertEqual((a + Money(50, "USD")).amount_cents, 1100)
        self.assertEqual((a - Money(1100, "USD")).amount_cents, -50)
        self.assertEqual((-a).amount_cents, -1050)
        self.assertTrue(Money.zero("EUR").is_zero())

    def test_currency_mismatch(self) -> None:
        with self.assertRaises(CurrencyMismatch):
            Money(1, "USD") + Money(1, "EUR")

    def test_allocate_and_percent(self) -> None:
        parts = Money(1000, "EUR").allocate([1, 1, 1])
        self.assertEqual([p.amount_cents for p in parts], [334, 333, 333])
        self.assertEqual(Money(1999, "EUR").percent(500).amount_cents, 100)

    def test_rejects_floats(self) -> None:
        with self.assertRaises(ValidationError):
            Money(10.5, "USD")  # type: ignore[arg-type]

    def test_format(self) -> None:
        self.assertEqual(format_cents(123456, "EUR"), "1,234.56 EUR")
        self.assertEqual(Money(-5, "USD").format(), "-0.05 USD")


if __name__ == "__main__":
    unittest.main()
