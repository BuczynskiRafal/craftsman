import unittest

from paystream import coupons
from paystream.coupons import Coupon
from paystream.errors import CatalogError, ValidationError
from tests.helpers import D


class CouponTest(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(CatalogError):
            Coupon("X")
        with self.assertRaises(CatalogError):
            Coupon("X", percent_off=10, amount_off=500)
        with self.assertRaises(CatalogError):
            Coupon("X", percent_off=150)
        with self.assertRaises(CatalogError):
            Coupon("X", percent_off=10, duration="repeating")

    def test_applies_by_duration(self):
        once = Coupon("A", percent_off=10)
        self.assertTrue(coupons.applies(once, 0))
        self.assertFalse(coupons.applies(once, 1))
        three = Coupon("B", percent_off=10, duration="repeating", duration_months=3)
        self.assertTrue(coupons.applies(three, 2))
        self.assertFalse(coupons.applies(three, 3))
        self.assertTrue(coupons.applies(Coupon("C", amount_off=1, duration="forever"), 99))

    def test_discount_for(self):
        self.assertEqual(coupons.discount_for(Coupon("A", percent_off=25), 3399), 850)
        self.assertEqual(coupons.discount_for(Coupon("A", percent_off=10), 2905), 291)
        self.assertEqual(coupons.discount_for(Coupon("B", amount_off=500), 2900), 500)
        self.assertEqual(coupons.discount_for(Coupon("B", amount_off=5000), 2900), 2900)
        self.assertEqual(coupons.discount_for(None, 2900), 0)
        self.assertEqual(coupons.discount_for(Coupon("A", percent_off=25), -300), 0)

    def test_redeemable(self):
        coupon = Coupon("A", percent_off=10, expires_on=D(2024, 3, 31), max_redemptions=2)
        coupons.check_redeemable(coupon, D(2024, 3, 31), 1)
        with self.assertRaises(ValidationError):
            coupons.check_redeemable(coupon, D(2024, 4, 1), 0)
        with self.assertRaises(ValidationError):
            coupons.check_redeemable(coupon, D(2024, 3, 1), 2)

    def test_describe(self):
        self.assertEqual(Coupon("A", percent_off=10).describe(), "10% off the first invoice")
        self.assertEqual(Coupon("B", amount_off=500, duration="forever").describe(), "$5.00 off forever")


if __name__ == "__main__":
    unittest.main()
