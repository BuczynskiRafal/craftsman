import unittest

from shopcart.errors import ConflictError
from shopcart.order import Order, OrderLine


def make_order(**overrides):
    values = dict(
        order_id="ord-000001",
        user_id="alice",
        cart_id="cart-000001",
        lines=[OrderLine("TEA-01", "Green tea", 2, 650, 1300)],
        subtotal_cents=1300,
        tax_cents=94,
        shipping_cents=599,
        total_cents=1993,
        placed_at="2026-03-02T09:00:00Z",
    )
    values.update(overrides)
    return Order(**values)


class OrderTest(unittest.TestCase):
    def test_transitions(self):
        order = make_order()
        order.transition("paid", "2026-03-02T10:00:00Z", "pay-1")
        order.transition("shipped", "2026-03-03T10:00:00Z", "TRK1")
        self.assertEqual(order.status, "shipped")
        self.assertEqual([h["to"] for h in order.history], ["paid", "shipped"])
        with self.assertRaises(ConflictError):
            order.transition("cancelled", "2026-03-04T10:00:00Z")

    def test_round_trip(self):
        order = make_order(coupon_code="SPRING10", coupon_cents=130)
        order.transition("paid", "2026-03-02T10:00:00Z")
        self.assertEqual(Order.from_dict(order.to_dict()), order)

    def test_old_orders_without_coupon_fields_load(self):
        data = make_order().to_dict()
        del data["coupon_code"], data["coupon_cents"], data["region"], data["history"]
        order = Order.from_dict(data)
        self.assertEqual(order.coupon_cents, 0)
        self.assertEqual(order.region, "US-CA")
        self.assertEqual(order.history, [])

    def test_item_count(self):
        order = make_order(lines=[OrderLine("A-1", "A", 2, 1, 2), OrderLine("B-1", "B", 3, 1, 3)])
        self.assertEqual(order.item_count(), 5)


if __name__ == "__main__":
    unittest.main()
