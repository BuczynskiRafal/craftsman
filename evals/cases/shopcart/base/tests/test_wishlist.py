import unittest

from shopcart import wishlist
from tests.helpers import make_catalog


class WishlistTest(unittest.TestCase):
    def test_rows_with_tier_prices(self):
        rows = wishlist.wishlist_view(make_catalog(), ["MUG-RED", "TEA-01"], "wholesale")
        self.assertEqual([r["price_display"] for r in rows], ["8.00", "6.50"])
        self.assertTrue(all(r["available"] for r in rows))

    def test_retired_products_are_unavailable(self):
        rows = wishlist.wishlist_view(make_catalog(), ["OLD-01"])
        self.assertEqual(rows, [{"sku": "OLD-01", "name": "Old kettle", "available": False, "price_display": None}])
        self.assertEqual(wishlist.missing_skus(make_catalog(), ["TEA-01", "OLD-01"]), ["OLD-01"])


if __name__ == "__main__":
    unittest.main()
