import unittest

from shopcart import notifications
from shopcart.events import Event
from tests.helpers import make_shop


class NotificationsTest(unittest.TestCase):
    def setUp(self):
        self.shop = make_shop()

    def render(self, event):
        return notifications.render(event, self.shop.accounts, self.shop.catalog)

    def test_order_placed(self):
        event = Event(
            1,
            "order.placed",
            "2026-03-02T10:00:00Z",
            {"order_id": "ord-000001", "account_id": "alice", "total_cents": 2599, "items": {"TEA-01": 2, "GONE-1": 1}},
        )
        message = self.render(event)
        self.assertEqual(message.to, "alice@example.com")
        self.assertIn("2 x Green tea", message.body)
        self.assertIn("1 x GONE-1", message.body)
        self.assertIn("Total: 25.99", message.body)

    def test_shipped_and_cancelled(self):
        shipped = self.render(Event(2, "order.shipped", "t", {"order_id": "ord-1", "account_id": "bob", "tracking": "TRK"}))
        self.assertEqual(shipped.to, "bob@example.com")
        self.assertIn("TRK", shipped.body)
        cancelled = self.render(Event(3, "order.cancelled", "t", {"order_id": "ord-1", "account_id": "bob"}))
        self.assertIn("no reason given", cancelled.body)

    def test_events_before_1_7(self):
        event = Event(5, "order.shipped", "t", {"order_id": "ord-1", "customer": "alice", "tracking": "TRK"})
        self.assertEqual(self.render(event).to, "alice@example.com")

    def test_savings_are_shown(self):
        data = {"order_id": "ord-2", "account_id": "bob", "total_cents": 900, "discount_cents": 150, "items": {}}
        message = self.render(Event(6, "order.placed", "t", data))
        self.assertIn("You saved: 1.50", message.body)

    def test_events_without_template(self):
        self.assertIsNone(self.render(Event(4, "cart.created", "t", {"cart_id": "c", "account_id": "bob"})))

    def test_end_to_end_from_checkout(self):
        cart = self.shop.carts.create_cart("bob")
        self.shop.carts.add_item(cart.cart_id, "TEA-02", 1)
        self.shop.checkout.checkout(cart.cart_id)
        message = self.render(list(self.shop.events.named("order.placed"))[0])
        self.assertEqual(message.to, "bob@example.com")


if __name__ == "__main__":
    unittest.main()
