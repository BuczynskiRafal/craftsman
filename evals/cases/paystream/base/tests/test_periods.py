import unittest

from paystream.periods import Period, add_months, day_count, days_between, next_period, period_starting
from tests.helpers import D


class PeriodsTest(unittest.TestCase):
    def test_add_months_clamps(self):
        self.assertEqual(add_months(D(2024, 1, 31), 1), D(2024, 2, 29))
        self.assertEqual(add_months(D(2023, 1, 31), 1), D(2023, 2, 28))
        self.assertEqual(add_months(D(2024, 11, 15), 3), D(2025, 2, 15))

    def test_anchor_day_recovers_after_february(self):
        self.assertEqual(add_months(D(2024, 2, 29), 1, anchor_day=31), D(2024, 3, 31))

    def test_period_length_excludes_end(self):
        period = period_starting(D(2024, 3, 1), "month")
        self.assertEqual(period, Period(D(2024, 3, 1), D(2024, 4, 1)))
        self.assertEqual(period.length_days, 31)
        self.assertTrue(period.contains(D(2024, 3, 31)))
        self.assertFalse(period.contains(D(2024, 4, 1)))

    def test_yearly_and_next(self):
        year = period_starting(D(2024, 2, 29), "year")
        self.assertEqual(year.end, D(2025, 2, 28))
        self.assertEqual(next_period(Period(D(2024, 1, 31), D(2024, 2, 29)), "month", 31).end, D(2024, 3, 31))

    def test_empty_period_rejected(self):
        with self.assertRaises(ValueError):
            Period(D(2024, 1, 1), D(2024, 1, 1))
        with self.assertRaises(ValueError):
            period_starting(D(2024, 1, 1), "week")

    def test_days_between(self):
        self.assertEqual(days_between(D(2024, 3, 1), D(2024, 3, 31)), 30)

    def test_day_count(self):
        self.assertEqual(day_count(D(2024, 3, 1), D(2024, 3, 31)), 31)
        self.assertEqual(day_count(D(2024, 3, 5), D(2024, 3, 5)), 1)

    def test_round_trip(self):
        period = Period(D(2024, 3, 1), D(2024, 4, 1))
        self.assertEqual(Period.from_dict(period.to_dict()), period)


if __name__ == "__main__":
    unittest.main()
