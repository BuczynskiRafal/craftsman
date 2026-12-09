import json
import tempfile
import unittest
from pathlib import Path

from paystream import catalog
from paystream.errors import CatalogError, NotFound


class CatalogTest(unittest.TestCase):
    def test_builtin(self):
        cat = catalog.builtin()
        self.assertEqual(cat.plan("pro").price, 2900)
        self.assertEqual([p.code for p in cat.addons()], ["extra-seat", "priority-support", "audit-log"])
        self.assertEqual(cat.coupon("welcome10").percent_off, 10)
        with self.assertRaises(NotFound):
            cat.plan("gold")

    def _load(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plans.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return catalog.load(path)

    def test_load_prices_as_strings_or_numbers(self):
        cat = self._load({
            "plans": [
                {"code": "basic", "name": "Basic", "price": "12.50"},
                {"code": "big", "price": 120, "interval": "year", "setup_fee": "15"},
            ],
            "coupons": [{"code": "half", "percent_off": 50, "duration": "repeating", "duration_months": 2},
                        {"code": "tenoff", "amount_off": "10.00", "duration": "forever"}],
        })
        self.assertEqual(cat.plan("basic").price, 1250)
        self.assertEqual(cat.plan("big").price, 12000)
        self.assertEqual(cat.plan("big").setup_fee, 1500)
        self.assertEqual(cat.plan("big").interval, "year")
        self.assertEqual(cat.coupon("HALF").duration_months, 2)
        self.assertEqual(cat.coupon("tenoff").amount_off, 1000)

    def test_bad_price_names_the_plan(self):
        with self.assertRaisesRegex(CatalogError, "plan basic price"):
            self._load({"plans": [{"code": "basic", "price": "12.505"}]})

    def test_bad_interval_and_duplicates(self):
        with self.assertRaises(CatalogError):
            self._load({"plans": [{"code": "x", "price": "1", "interval": "week"}]})
        with self.assertRaises(CatalogError):
            self._load({"plans": [{"code": "x", "price": "1"}, {"code": "x", "price": "2"}]})

    def test_unreadable_file(self):
        with self.assertRaises(CatalogError):
            catalog.load(Path("/nonexistent/plans.json"))


if __name__ == "__main__":
    unittest.main()
