import unittest

from shopcart.errors import ConflictError, DiscountError, OutOfStock, ValidationError
from tests.helpers import make_shop


class CheckoutTest(unittest.TestCase):
    def setUp(self):
        self.shop = make_shop()
        self.cart = self.shop.carts.create_cart("alice")

    def add(self, sku, qty):
        self.shop.carts.add_item(self.cart.cart_id, sku, qty)

    def test_checkout_creates_order_and_takes_stock(self):
        self.add("TEA-01", 2)
        self.add("MUG-RED", 1)
        order = self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual(order.order_id, "ord-000001")
        self.assertEqual(order.account_id, "alice")
        self.assertEqual(order.subtotal_cents, 2500)
        self.assertEqual(order.total_cents, 2500 + 181 + 599)
        self.assertEqual(self.shop.inventory.on_hand("TEA-01"), 48)
        self.assertEqual(self.shop.carts.get_cart(self.cart.cart_id).status, "checked_out")
        placed = list(self.shop.events.named("order.placed"))
        self.assertEqual(placed[0].data["items"], {"TEA-01": 2, "MUG-RED": 1})
        self.assertEqual(placed[0].data["account_id"], "alice")

    def test_discounts_on_order(self):
        self.add("POT-01", 1)
        self.add("TEA-02", 3)
        self.shop.carts.apply_code(self.cart.cart_id, "SPRING10")
        self.shop.carts.apply_code(self.cart.cart_id, "TEA3FOR2")
        order = self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual([d["rule_id"] for d in order.discounts], ["tea3for2", "spring"])
        self.assertEqual(order.discount_cents, 550 + 450)
        self.assertEqual(order.total_cents, 5050 - 1000 + order.tax_cents + order.shipping_cents)
        self.assertEqual((order.coupon_code, order.coupon_cents), (None, 0))
        placed = list(self.shop.events.named("order.placed"))[0]
        self.assertEqual(placed.data["discount_cents"], 1000)

    def test_discount_uses_are_counted(self):
        self.add("POT-01", 1)
        self.shop.carts.apply_code(self.cart.cart_id, "WELCOME15")
        order = self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual(order.discount_cents, 510)
        entries = self.shop.usage.entries_for("alice")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["order_id"], order.order_id)

    def test_strict_discount(self):
        self.add("TEA-01", 1)
        self.shop.carts.apply_code(self.cart.cart_id, "FIVEOFF")
        with self.assertRaises(DiscountError):
            self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual(self.shop.inventory.available("TEA-01"), 50)
        self.assertEqual(self.shop.usage.entries_for("alice"), [])

    def test_region_and_tier_of_account(self):
        cart = self.shop.carts.create_cart("bob")
        self.shop.carts.add_item(cart.cart_id, "MUG-RED", 2)
        order = self.shop.checkout.checkout(cart.cart_id)
        self.assertEqual(order.region, "US-NY")
        self.assertEqual(order.subtotal_cents, 1600)
        self.assertEqual(order.tax_cents, 64)

    def test_out_of_stock_keeps_cart_open(self):
        self.add("POT-01", 4)
        with self.assertRaises(OutOfStock):
            self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual(self.shop.carts.get_cart(self.cart.cart_id).status, "open")

    def test_empty_and_closed(self):
        with self.assertRaises(ValidationError):
            self.shop.checkout.checkout(self.cart.cart_id)
        self.add("TEA-01", 1)
        self.shop.checkout.checkout(self.cart.cart_id)
        with self.assertRaises(ConflictError):
            self.shop.checkout.checkout(self.cart.cart_id)

    def test_failed_save_releases_reservation(self):
        self.add("TEA-01", 1)

        def broken(order):
            raise OSError("disk full")

        self.shop.store.save_order = broken
        with self.assertRaises(OSError):
            self.shop.checkout.checkout(self.cart.cart_id)
        self.assertEqual(self.shop.inventory.available("TEA-01"), 50)


if __name__ == "__main__":
    unittest.main()
