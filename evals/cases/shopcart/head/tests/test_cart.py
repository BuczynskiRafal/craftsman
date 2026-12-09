import unittest

from shopcart.cart import MAX_CODES, Cart
from shopcart.errors import ConflictError, NotFound, ValidationError

T1 = "2026-03-02T09:00:00Z"
T2 = "2026-03-02T09:05:00Z"


class CartTest(unittest.TestCase):
    def make(self):
        return Cart("cart-000001", "alice", created_at=T1, updated_at=T1)

    def test_add_merges_lines_and_keeps_order(self):
        cart = self.make()
        cart.add("tea-01", 2, T1)
        cart.add("MUG-RED", 1, T1)
        cart.add("TEA-01", 3, T2)
        self.assertEqual([(l.sku, l.quantity) for l in cart.lines], [("TEA-01", 5), ("MUG-RED", 1)])
        self.assertEqual(cart.version, 3)
        self.assertEqual(cart.updated_at, T2)
        self.assertEqual(cart.item_count(), 6)

    def test_add_respects_max_quantity(self):
        cart = self.make()
        cart.add("TEA-01", 90, T1)
        with self.assertRaises(ValidationError):
            cart.add("TEA-01", 10, T1)
        self.assertEqual(cart.line("TEA-01").quantity, 90)

    def test_set_quantity_zero_removes(self):
        cart = self.make()
        cart.add("TEA-01", 2, T1)
        cart.set_quantity("TEA-01", 0, T2)
        self.assertTrue(cart.is_empty())
        with self.assertRaises(NotFound):
            cart.set_quantity("TEA-01", 1, T2)

    def test_closed_cart_cannot_change(self):
        cart = self.make()
        cart.status = "checked_out"
        with self.assertRaises(ConflictError):
            cart.add("TEA-01", 1, T1)
        with self.assertRaises(ConflictError):
            cart.add_code("SPRING10", T1)

    def test_round_trip(self):
        cart = self.make()
        cart.add("TEA-01", 2, T1)
        cart.add_code("spring10", T2)
        cart.add_code("FIVEOFF", T2)
        again = Cart.from_dict(cart.to_dict())
        self.assertEqual(again, cart)
        self.assertEqual(again.discount_codes, ["SPRING10", "FIVEOFF"])

    def test_from_dict_defaults(self):
        cart = Cart.from_dict({"cart_id": "cart-000009", "account_id": "bob"})
        self.assertEqual(cart.lines, [])
        self.assertEqual(cart.discount_codes, [])
        self.assertEqual(cart.status, "open")

    def test_carts_before_1_7(self):
        old = {"cart_id": "cart-000003", "user_id": "bob", "coupon_code": "spring10", "version": 4}
        cart = Cart.from_dict(old)
        self.assertEqual(cart.account_id, "bob")
        self.assertEqual(cart.discount_codes, ["SPRING10"])
        self.assertEqual(cart.version, 4)
        plain = Cart.from_dict({"cart_id": "cart-000004", "user_id": "bob", "coupon_code": None})
        self.assertEqual(plain.discount_codes, [])

    def test_codes(self):
        cart = self.make()
        self.assertTrue(cart.add_code("SPRING10", T1))
        self.assertFalse(cart.add_code("spring10", T2))
        self.assertEqual(cart.version, 1)
        cart.remove_code("SPRING10", T2)
        self.assertEqual(cart.discount_codes, [])
        with self.assertRaises(NotFound):
            cart.remove_code("SPRING10", T2)

    def test_code_limit(self):
        cart = self.make()
        for n in range(MAX_CODES):
            cart.add_code(f"CODE{n}", T1)
        with self.assertRaises(ValidationError):
            cart.add_code("ONEMORE", T1)


if __name__ == "__main__":
    unittest.main()
