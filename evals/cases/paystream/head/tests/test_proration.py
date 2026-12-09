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

    def test_amounts_are_cents(self):
        amount = proration.prorated(2900, MARCH, D(2024, 3, 20))
        self.assertIsInstance(amount, int)
        self.assertEqual(amount, 1216)

    def test_fraction_shrinks_towards_the_end(self):
        early = proration.remaining_fraction(APRIL, D(2024, 4, 5))
        late = proration.remaining_fraction(APRIL, D(2024, 4, 25))
        self.assertGreater(early, late)
        self.assertGreater(late, 0)

    def test_outside_period(self):
        with self.assertRaises(ValidationError):
            proration.prorated(3000, APRIL, D(2024, 5, 1))
        with self.assertRaises(ValidationError):
            proration.days_left(APRIL, D(2024, 3, 31))

    def test_upgrade_on_first_day_charges_full_difference(self):
        starter, pro = self.cat.plan("starter"), self.cat.plan("pro")
        lines = proration.change_lines(starter, 1, pro, 1, APRIL, APRIL.start)
        self.assertEqual([line.kind for line in lines], ["proration", "proration"])
        self.assertEqual(lines[0].amount, -proration.prorated(starter.price, APRIL, APRIL.start))
        self.assertEqual(lines[1].amount, proration.prorated(pro.price, APRIL, APRIL.start))

    def test_downgrade_is_negative(self):
        lines = proration.change_lines(self.cat.plan("team"), 1, self.cat.plan("pro"), 1, APRIL, D(2024, 4, 11))
        self.assertEqual([line.amount for line in lines], [-6930, 2030])
        self.assertEqual(proration.net_change(lines), -4900)

    def test_quantity_change(self):
        pro = self.cat.plan("pro")
        lines = proration.change_lines(pro, 2, pro, 5, APRIL, D(2024, 4, 21))
        self.assertEqual([line.amount for line in lines], [-2127, 5317])
        self.assertTrue(all(line.kind == "proration" for line in lines))

    def test_free_side_has_no_line(self):
        seat = self.cat.plan("extra-seat")
        lines = proration.change_lines(seat, 0, seat, 2, APRIL, D(2024, 4, 11))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].unit_price, 499)


if __name__ == "__main__":
    unittest.main()
