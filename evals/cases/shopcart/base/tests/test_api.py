import unittest

from shopcart.api import ShopAPI
from shopcart.errors import Forbidden, ValidationError
from tests.helpers import make_shop


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.shop = make_shop()
        self.api = ShopAPI(self.shop)
        self.alice = self.api.login("alice")
        self.bob = self.api.login("bob")
        self.staff = self.api.login("staff")

    def test_products_use_tier_prices(self):
        retail = {p["sku"]: p["price_cents"] for p in self.api.list_products(self.alice, "kitchen")}
        wholesale = {p["sku"]: p["price_cents"] for p in self.api.list_products(self.bob, "kitchen")}
        self.assertEqual(retail["MUG-RED"], 1200)
        self.assertEqual(wholesale["MUG-RED"], 800)
        self.assertNotIn("OLD-01", retail)

    def test_product_listing_is_cached(self):
        self.api.list_products(self.alice)
        self.api.list_products(self.alice)
        self.assertEqual(self.shop.listing_cache.hits, 1)

    def test_cart_flow(self):
        cart = self.api.open_cart(self.alice)
        cart = self.api.add_item(self.alice, cart["cart_id"], "TEA-01", 2)
        self.assertEqual(cart["quote"]["subtotal_cents"], 1300)
        cart = self.api.apply_coupon(self.alice, cart["cart_id"], "SPRING10")
        self.assertEqual(cart["quote"]["coupon_cents"], 130)
        cart = self.api.set_quantity(self.alice, cart["cart_id"], "TEA-01", 0)
        self.assertEqual(cart["items"], [])

    def test_other_accounts_cart_is_forbidden(self):
        cart = self.api.open_cart(self.alice)
        for call in (
            lambda: self.api.get_cart(self.bob, cart["cart_id"]),
            lambda: self.api.add_item(self.bob, cart["cart_id"], "TEA-01", 1),
            lambda: self.api.set_quantity(self.bob, cart["cart_id"], "TEA-01", 0),
            lambda: self.api.remove_item(self.bob, cart["cart_id"], "TEA-01"),
            lambda: self.api.apply_coupon(self.bob, cart["cart_id"], "SPRING10"),
            lambda: self.api.remove_coupon(self.bob, cart["cart_id"]),
            lambda: self.api.checkout(self.bob, cart["cart_id"]),
        ):
            with self.assertRaises(Forbidden):
                call()

    def test_staff_acts_for_customer(self):
        cart = self.api.open_cart(self.staff, on_behalf_of="alice")
        self.assertEqual(cart["user_id"], "alice")
        self.api.add_item(self.staff, cart["cart_id"], "TEA-01", 1)
        with self.assertRaises(Forbidden):
            self.api.open_cart(self.bob, on_behalf_of="alice")

    def test_orders_are_cached_and_cleared(self):
        cart = self.api.open_cart(self.alice)
        self.api.add_item(self.alice, cart["cart_id"], "TEA-01", 1)
        self.assertEqual(self.api.list_orders(self.alice), [])
        order = self.api.checkout(self.alice, cart["cart_id"])
        self.assertEqual([o["order_id"] for o in self.api.list_orders(self.alice)], [order["order_id"]])
        self.api.cancel_order(self.alice, order["order_id"])
        self.assertEqual(self.api.list_orders(self.alice)[0]["status"], "cancelled")

    def test_order_access(self):
        cart = self.api.open_cart(self.alice)
        self.api.add_item(self.alice, cart["cart_id"], "TEA-01", 1)
        order = self.api.checkout(self.alice, cart["cart_id"])
        with self.assertRaises(Forbidden):
            self.api.get_order(self.bob, order["order_id"])
        with self.assertRaises(Forbidden):
            self.api.mark_paid(self.alice, order["order_id"], "x")
        self.api.mark_paid(self.staff, order["order_id"], "pay-1")
        with self.assertRaises(ValidationError):
            self.api.cancel_order(self.alice, order["order_id"])
        self.assertEqual(self.api.cancel_order(self.staff, order["order_id"])["status"], "cancelled")

    def test_expired_session(self):
        session = self.api.login("alice", ttl_minutes=1)
        self.shop.clock.advance(minutes=2)
        with self.assertRaises(Forbidden):
            self.api.list_products(session)

    def test_wishlist_and_loyalty(self):
        self.api.add_to_wishlist(self.alice, "pot-01")
        rows = self.api.get_wishlist(self.alice)
        self.assertEqual(rows[0]["sku"], "POT-01")
        cart = self.api.open_cart(self.alice)
        self.api.add_item(self.alice, cart["cart_id"], "POT-01", 1)
        self.api.checkout(self.alice, cart["cart_id"])
        self.assertEqual(self.api.loyalty(self.alice)["points"], 34)
        self.assertEqual(self.api.loyalty(self.staff, on_behalf_of="alice")["points"], 34)


if __name__ == "__main__":
    unittest.main()
