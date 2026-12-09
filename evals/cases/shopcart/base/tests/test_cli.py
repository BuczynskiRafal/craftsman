import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from shopcart import cli
from shopcart.accounts import Account
from shopcart.app import Shop
from shopcart.clock import FixedClock
from tests.helpers import START, make_catalog


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)
        catalog_rows = [p.to_dict() for p in make_catalog().products(include_retired=True)]
        (self.data / "catalog.json").write_text(json.dumps(catalog_rows), encoding="utf-8")
        (self.data / "inventory.json").write_text(json.dumps({"TEA-01": 10, "POT-01": 2}), encoding="utf-8")
        (self.data / "coupons.json").write_text(json.dumps([{"code": "SPRING10", "percent": "10"}]), encoding="utf-8")
        self.clock = FixedClock(START)
        shop = Shop.open(self.data, self.clock)
        shop.accounts.add(Account("alice", "alice@example.com", "Alice"))
        shop.accounts.add(Account("staff", "staff@example.com", "Sam", is_staff=True))

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        shop = Shop.open(self.data, self.clock)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--data", str(self.data), *argv], shop=shop)
        return code, out.getvalue(), err.getvalue()

    def ok(self, *argv):
        code, out, err = self.run_cli(*argv)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_cart_to_order(self):
        cart = self.ok("cart", "open", "--user", "alice")
        cart_id = cart["cart_id"]
        self.ok("cart", "add", cart_id, "TEA-01", "3", "--user", "alice")
        shown = self.ok("cart", "coupon", cart_id, "spring10", "--user", "alice")
        self.assertEqual(shown["quote"]["coupon_cents"], 195)
        order = self.ok("checkout", cart_id, "--user", "alice")
        self.assertEqual(order["status"], "placed")
        self.assertEqual(json.loads((self.data / "inventory.json").read_text(encoding="utf-8"))["TEA-01"], 7)
        orders = self.ok("orders", "--as", "alice", "--user", "staff")
        self.assertEqual([o["order_id"] for o in orders], [order["order_id"]])
        self.assertEqual(self.ok("report", "products"), [["TEA-01", 3]])
        self.assertEqual(self.ok("report", "products", "--limit", "1"), [["TEA-01", 3]])

    def test_set_zero_removes_line(self):
        cart_id = self.ok("cart", "open", "--user", "alice")["cart_id"]
        self.ok("cart", "add", cart_id, "TEA-01", "1", "--user", "alice")
        shown = self.ok("cart", "set", cart_id, "TEA-01", "0", "--user", "alice")
        self.assertEqual(shown["items"], [])

    def test_errors_exit_2(self):
        code, _, err = self.run_cli("cart", "add", "cart-000009", "TEA-01", "1", "--user", "alice")
        self.assertEqual(code, 2)
        self.assertIn("not_found", err)
        code, _, err = self.run_cli("orders", "--user", "alice", "--as", "staff")
        self.assertEqual(code, 2)
        self.assertIn("forbidden", err)

    def test_export(self):
        cart_id = self.ok("cart", "open", "--user", "alice")["cart_id"]
        self.ok("cart", "add", cart_id, "POT-01", "1", "--user", "alice")
        self.ok("checkout", cart_id, "--user", "alice")
        self.assertEqual(self.ok("points", "--user", "alice")["points"], 34)
        target = self.data / "orders.csv"
        self.ok("export", str(target))
        rows = list(csv.DictReader(io.StringIO(target.read_text(encoding="utf-8"))))
        self.assertEqual(rows[0]["user_id"], "alice")
        self.assertEqual(rows[0]["subtotal"], "34.00")

    def test_products(self):
        rows = self.ok("products", "--category", "pantry", "--user", "alice")
        self.assertEqual([r["sku"] for r in rows], ["TEA-01", "TEA-02"])


if __name__ == "__main__":
    unittest.main()
