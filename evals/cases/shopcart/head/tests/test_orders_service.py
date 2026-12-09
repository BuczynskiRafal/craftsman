import unittest

from shopcart.errors import ConflictError
from tests.helpers import make_shop


class OrderServiceTest(unittest.TestCase):
    def setUp(self):
        self.shop = make_shop()
        cart = self.shop.carts.create_cart("alice")
        self.shop.carts.add_item(cart.cart_id, "POT-01", 2)
        self.order = self.shop.checkout.checkout(cart.cart_id)

    def test_list_orders(self):
        self.assertEqual([o.order_id for o in self.shop.orders.list_orders("alice")], [self.order.order_id])
        self.assertEqual(self.shop.orders.list_orders("bob"), [])

    def test_pay_and_ship(self):
        self.shop.orders.mark_paid(self.order.order_id, "pay-1")
        shipped = self.shop.orders.mark_shipped(self.order.order_id, "TRK-9")
        self.assertEqual(shipped.status, "shipped")
        self.assertEqual([e.name for e in self.shop.events.all()][-2:], ["order.paid", "order.shipped"])

    def test_cancel_restocks(self):
        self.assertEqual(self.shop.inventory.on_hand("POT-01"), 1)
        cancelled = self.shop.orders.cancel(self.order.order_id, "changed mind")
        self.assertEqual(cancelled.status, "cancelled")
        self.assertEqual(self.shop.inventory.on_hand("POT-01"), 3)
        event = list(self.shop.events.named("order.cancelled"))[0]
        self.assertEqual(event.data["reason"], "changed mind")

    def test_cancel_gives_discount_uses_back(self):
        self.shop.usage.record("alice", "welcome", self.order.order_id)
        self.shop.orders.cancel(self.order.order_id)
        self.assertEqual(self.shop.usage.count("alice", "welcome"), 0)

    def test_cannot_cancel_shipped(self):
        self.shop.orders.mark_paid(self.order.order_id, "pay-1")
        self.shop.orders.mark_shipped(self.order.order_id, "TRK-9")
        with self.assertRaises(ConflictError):
            self.shop.orders.cancel(self.order.order_id)


if __name__ == "__main__":
    unittest.main()
