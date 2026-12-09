import unittest

from shopcart.errors import ConflictError, CouponError, NotFound, ValidationError
from tests.helpers import make_shop


class CartServiceTest(unittest.TestCase):
    def setUp(self):
        self.shop = make_shop()
        self.carts = self.shop.carts

    def test_create_and_open(self):
        cart = self.carts.create_cart("alice")
        self.assertEqual(cart.cart_id, "cart-000001")
        self.assertEqual(self.carts.open_cart_for("alice").cart_id, "cart-000001")
        self.assertEqual(self.carts.open_cart_for("bob").cart_id, "cart-000002")
        with self.assertRaises(NotFound):
            self.carts.create_cart("nobody")

    def test_add_item_logs_event(self):
        cart = self.carts.create_cart("alice")
        self.carts.add_item(cart.cart_id, "tea-01", 2)
        self.carts.add_item(cart.cart_id, "TEA-01", 1)
        stored = self.carts.get_cart(cart.cart_id)
        self.assertEqual(stored.line("TEA-01").quantity, 3)
        added = [e.data for e in self.shop.events.named("cart.item_added")]
        self.assertEqual([d["quantity"] for d in added], [2, 3])
        self.assertEqual(added[0]["user_id"], "alice")

    def test_cannot_add_retired_or_unknown(self):
        cart = self.carts.create_cart("alice")
        with self.assertRaises(ValidationError):
            self.carts.add_item(cart.cart_id, "OLD-01", 1)
        with self.assertRaises(NotFound):
            self.carts.add_item(cart.cart_id, "NOPE-1", 1)

    def test_expected_version(self):
        cart = self.carts.create_cart("alice")
        self.carts.add_item(cart.cart_id, "TEA-01", 1, expected_version=0)
        with self.assertRaises(ConflictError):
            self.carts.add_item(cart.cart_id, "TEA-01", 1, expected_version=0)

    def test_set_quantity_and_remove(self):
        cart = self.carts.create_cart("alice")
        self.carts.add_item(cart.cart_id, "TEA-01", 1)
        self.carts.set_quantity(cart.cart_id, "TEA-01", 4)
        self.assertEqual(self.carts.get_cart(cart.cart_id).line("TEA-01").quantity, 4)
        self.carts.remove_item(cart.cart_id, "TEA-01")
        self.assertTrue(self.carts.get_cart(cart.cart_id).is_empty())

    def test_coupons(self):
        cart = self.carts.create_cart("alice")
        self.carts.apply_coupon(cart.cart_id, "spring10")
        self.assertEqual(self.carts.get_cart(cart.cart_id).coupon_code, "SPRING10")
        with self.assertRaises(CouponError):
            self.carts.apply_coupon(cart.cart_id, "NOSUCH")
        self.carts.remove_coupon(cart.cart_id)
        self.assertIsNone(self.carts.get_cart(cart.cart_id).coupon_code)

    def test_abandon_stale(self):
        old = self.carts.create_cart("alice")
        self.shop.clock.advance(days=40)
        fresh = self.carts.create_cart("bob")
        done = self.carts.abandon_stale("2026-03-20T00:00:00Z")
        self.assertEqual(done, [old.cart_id])
        self.assertEqual(self.carts.get_cart(fresh.cart_id).status, "open")


if __name__ == "__main__":
    unittest.main()
