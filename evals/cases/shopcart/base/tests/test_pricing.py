import unittest

from shopcart.cart import Cart
from shopcart.errors import CouponError, ValidationError
from shopcart.pricing import quote
from tests.helpers import START, make_catalog, make_coupons

T = "2026-03-02T09:00:00Z"


def cart_with(*items, coupon=None):
    cart = Cart("cart-000001", "alice")
    for sku, qty in items:
        cart.add(sku, qty, T)
    cart.coupon_code = coupon
    return cart


class QuoteTest(unittest.TestCase):
    def setUp(self):
        self.catalog = make_catalog()
        self.coupons = make_coupons()

    def q(self, cart, **kw):
        kw.setdefault("tier", "retail")
        kw.setdefault("region", "US-CA")
        return quote(cart, self.catalog, coupons=self.coupons, now=START, **kw)

    def test_plain_cart(self):
        result = self.q(cart_with(("TEA-01", 2), ("MUG-RED", 1)))
        self.assertEqual([l.sku for l in result.lines], ["TEA-01", "MUG-RED"])
        self.assertEqual(result.subtotal_cents, 2500)
        self.assertEqual(result.tax_cents, 181)  # 7.25% of 25.00 = 1.8125
        self.assertEqual(result.shipping_cents, 599)
        self.assertEqual(result.total_cents, 2500 + 181 + 599)

    def test_wholesale_prices_and_flat_shipping(self):
        result = self.q(cart_with(("POT-01", 3)), tier="wholesale", region="US-NY")
        self.assertEqual(result.subtotal_cents, 7500)
        self.assertEqual(result.shipping_cents, 599)
        self.assertEqual(result.tax_cents, 300)

    def test_percent_coupon_before_tax(self):
        result = self.q(cart_with(("POT-01", 1), ("TEA-01", 1), coupon="SPRING10"))
        self.assertEqual(result.subtotal_cents, 4050)
        self.assertEqual(result.coupon_cents, 405)
        self.assertEqual(result.goods_cents, 3645)
        self.assertEqual(result.tax_cents, 264)

    def test_free_shipping_after_coupon(self):
        cart = cart_with(("POT-01", 1), ("MUG-RED", 1), coupon="SPRING10")
        result = self.q(cart)
        self.assertEqual(result.goods_cents, 4140)
        self.assertEqual(result.shipping_cents, 599)
        cart.add("TEA-01", 2, T)
        self.assertEqual(self.q(cart).shipping_cents, 0)

    def test_unusable_coupon_is_a_note_unless_strict(self):
        cart = cart_with(("TEA-01", 1), coupon="FIVEOFF")
        result = self.q(cart)
        self.assertEqual(result.coupon_cents, 0)
        self.assertEqual(len(result.notes), 1)
        with self.assertRaises(CouponError):
            self.q(cart, strict=True)

    def test_retired_product_cannot_be_priced(self):
        cart = cart_with(("TEA-01", 1))
        cart.lines[0].sku = "OLD-01"
        with self.assertRaises(ValidationError):
            self.q(cart)

    def test_extra_items_cost_shipping(self):
        result = self.q(cart_with(("TEA-02", 7)))
        self.assertEqual(result.subtotal_cents, 3850)
        self.assertEqual(result.shipping_cents, 599 + 2 * 50)

    def test_empty_cart(self):
        result = self.q(cart_with())
        self.assertEqual(result.total_cents, 0)


if __name__ == "__main__":
    unittest.main()
