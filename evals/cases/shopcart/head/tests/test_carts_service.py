import unittest

from shopcart.errors import ConflictError, DiscountError, NotFound, ValidationError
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
        self.assertEqual(added[0]["account_id"], "alice")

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

    def test_discount_codes(self):
        cart = self.carts.create_cart("alice")
        self.carts.apply_code(cart.cart_id, "spring10")
        self.carts.apply_code(cart.cart_id, "TEA3FOR2")
        self.carts.apply_code(cart.cart_id, "SPRING10")
        self.assertEqual(self.carts.get_cart(cart.cart_id).discount_codes, ["SPRING10", "TEA3FOR2"])
        with self.assertRaises(DiscountError):
            self.carts.apply_code(cart.cart_id, "NOSUCH")
        with self.assertRaises(DiscountError):
            self.carts.apply_code(cart.cart_id, "OLDCODE")
        self.carts.remove_code(cart.cart_id, "spring10")
        self.assertEqual(self.carts.get_cart(cart.cart_id).discount_codes, ["TEA3FOR2"])
        applied = [e.data for e in self.shop.events.named("cart.discount_applied")]
        self.assertEqual([d["code"] for d in applied], ["SPRING10", "TEA3FOR2"])
        self.assertEqual(applied[0]["by"], "alice")

    def test_used_up_code_cannot_be_applied(self):
        self.shop.usage.record("alice", "welcome", "ord-000001")
        cart = self.carts.create_cart("alice")
        with self.assertRaises(DiscountError):
            self.carts.apply_code(cart.cart_id, "WELCOME15")
        other = self.carts.create_cart("bob")
        self.carts.apply_code(other.cart_id, "WELCOME15")

    def test_abandon_stale(self):
        old = self.carts.create_cart("alice")
        self.shop.clock.advance(days=40)
        fresh = self.carts.create_cart("bob")
        done = self.carts.abandon_stale("2026-03-20T00:00:00Z")
        self.assertEqual(done, [old.cart_id])
        self.assertEqual(self.carts.get_cart(fresh.cart_id).status, "open")


if __name__ == "__main__":
    unittest.main()
