import unittest

from shopcart import loyalty
from tests.test_order import make_order


class LoyaltyTest(unittest.TestCase):
    def test_points_on_goods_after_coupon(self):
        self.assertEqual(loyalty.points_for_order(make_order()), 13)
        self.assertEqual(loyalty.points_for_order(make_order(subtotal_cents=5000, coupon_cents=1000)), 40)

    def test_cancelled_orders_earn_nothing(self):
        order = make_order()
        order.transition("cancelled", "2026-03-02T10:00:00Z")
        self.assertEqual(loyalty.points_for_order(order), 0)

    def test_balance_and_levels(self):
        orders = [make_order(subtotal_cents=30000), make_order(subtotal_cents=25050)]
        self.assertEqual(loyalty.balance(orders), 550)
        self.assertEqual(loyalty.level_for(550), "silver")
        self.assertEqual(loyalty.level_for(0), "member")
        self.assertEqual(loyalty.level_for(2000), "gold")
        self.assertEqual(loyalty.points_to_next_level(550), 1450)
        self.assertIsNone(loyalty.points_to_next_level(2500))


if __name__ == "__main__":
    unittest.main()
