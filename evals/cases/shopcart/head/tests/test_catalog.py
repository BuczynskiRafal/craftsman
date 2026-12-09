import json
import tempfile
import unittest
from pathlib import Path

from shopcart.catalog import Catalog, Product
from shopcart.errors import NotFound, ValidationError
from tests.helpers import make_catalog


class CatalogTest(unittest.TestCase):
    def test_get_and_tier_price(self):
        catalog = make_catalog()
        mug = catalog.get("mug-red")
        self.assertEqual(mug.price_for("retail"), 1200)
        self.assertEqual(mug.price_for("wholesale"), 800)
        self.assertEqual(catalog.get("TEA-01").price_for("wholesale"), 650)

    def test_unknown_sku(self):
        catalog = make_catalog()
        self.assertIsNone(catalog.get("NOPE-1"))
        with self.assertRaises(NotFound):
            catalog.retire("NOPE-1")

    def test_index_and_contains(self):
        catalog = make_catalog()
        self.assertEqual(catalog["mug-red"].sku, "MUG-RED")
        self.assertIn("tea-01", catalog)
        self.assertNotIn("NOPE-1", catalog)

    def test_retired_products_are_found_but_not_listed(self):
        catalog = make_catalog()
        self.assertFalse(catalog.get("OLD-01").active)
        self.assertNotIn("OLD-01", [p.sku for p in catalog.products()])
        self.assertIn("OLD-01", [p.sku for p in catalog.products(include_retired=True)])

    def test_products_by_category_sorted(self):
        skus = [p.sku for p in make_catalog().products("kitchen")]
        self.assertEqual(skus, ["MUG-BLUE", "MUG-RED", "POT-01"])

    def test_retire(self):
        catalog = make_catalog()
        catalog.retire("TEA-02")
        self.assertIn("pantry", catalog.categories())
        self.assertEqual([p.sku for p in catalog.products("pantry")], ["TEA-01"])

    def test_duplicate_and_negative(self):
        catalog = make_catalog()
        with self.assertRaises(ValidationError):
            catalog.add(Product("TEA-01", "x", "pantry", 1))
        with self.assertRaises(ValidationError):
            Product("NEG-1", "x", "pantry", -1)

    def test_load(self):
        rows = [{"sku": "ab-1", "name": "AB", "price_cents": 100, "tier_prices": {"wholesale": "90"}}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            catalog = Catalog.load(path)
        product = catalog.get("AB-1")
        self.assertEqual(product.category, "misc")
        self.assertEqual(product.price_for("wholesale"), 90)
        self.assertEqual(Product.from_dict(product.to_dict()), product)


if __name__ == "__main__":
    unittest.main()
