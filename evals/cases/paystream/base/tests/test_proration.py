import unittest

from paystream import catalog, proration
from paystream.errors import ValidationError
from paystream.periods import Period
from tests.helpers import D

MARCH = Period(D(2024, 3, 1), D(2024, 4, 1))  # 31 days
APRIL = Period(D(2024, 4, 1), D(2024, 5, 1))  # 30 days


class ProrationTest(unittest.TestCase):
    def setUp(self):
        self.cat = catalog.builtin()

    def test_first_day_is_whole_period(self):
        self.assertEqual(proration.remaining_fraction(APRIL, D(2024, 4, 1)), 1.0)
        self.assertEqual(proration.prorated(30.0, APRIL, D(2024, 4, 1)), 30.0)

    def test_last_day_is_one_day(self):
        self.assertEqual(proration.prorated(30.0, APRIL, D(2024, 4, 30)), 1.0)

    def test_middle(self):
        self.assertEqual(proration.prorated(29.0, MARCH, D(2024, 3, 16)), 14.97)

    def test_outside_period(self):
        with self.assertRaises(ValidationError):
            proration.prorated(30.0, APRIL, D(2024, 5, 1))
        with self.assertRaises(ValidationError):
            proration.remaining_fraction(APRIL, D(2024, 3, 31))

    def test_upgrade_on_first_day_charges_full_difference(self):
        lines = proration.change_lines(self.cat.plan("starter"), 1, self.cat.plan("pro"), 1, APRIL, D(2024, 4, 1))
        self.assertEqual([line.amount for line in lines], [-9.99, 29.0])
        self.assertEqual(proration.net_change(lines), 19.01)

    def test_downgrade_is_negative(self):
        lines = proration.change_lines(self.cat.plan("team"), 1, self.cat.plan("pro"), 1, APRIL, D(2024, 4, 16))
        self.assertEqual([line.amount for line in lines], [-49.5, 14.5])
        self.assertEqual(proration.net_change(lines), -35.0)

    def test_quantity_change(self):
        pro = self.cat.plan("pro")
        lines = proration.change_lines(pro, 2, pro, 5, APRIL, D(2024, 4, 21))
        self.assertEqual([line.amount for line in lines], [-19.33, 48.33])
        self.assertTrue(all(line.kind == "proration" for line in lines))

    def test_free_side_has_no_line(self):
        seat = self.cat.plan("extra-seat")
        lines = proration.change_lines(seat, 0, seat, 2, APRIL, D(2024, 4, 1))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].amount, 9.98)


if __name__ == "__main__":
    unittest.main()
