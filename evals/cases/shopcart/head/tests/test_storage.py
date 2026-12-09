import json
import tempfile
import unittest
from pathlib import Path

from shopcart.accounts import Account
from shopcart.cart import Cart
from shopcart.errors import NotFound
from shopcart.storage import JsonStore, MemoryStore
from tests.test_order import make_order

T = "2026-03-02T09:00:00Z"


class StoreContract:
    """The contract of storage/base.py, run against every store."""

    def make_store(self):
        raise NotImplementedError

    def setUp(self):
        self.store = self.make_store()

    def test_accounts(self):
        self.store.save_account(Account("alice", "a@example.com", "Alice"))
        self.assertTrue(self.store.has_account("alice"))
        self.assertFalse(self.store.has_account("bob"))
        self.assertEqual(self.store.load_account("alice").name, "Alice")
        with self.assertRaises(NotFound):
            self.store.load_account("bob")

    def test_loaded_objects_are_copies(self):
        cart = Cart("cart-000001", "alice")
        cart.add("TEA-01", 1, T)
        self.store.save_cart(cart)
        loaded = self.store.load_cart("cart-000001")
        loaded.lines[0].quantity = 50
        self.assertEqual(self.store.load_cart("cart-000001").lines[0].quantity, 1)

    def test_list_carts_filters(self):
        for n, (user, status) in enumerate([("alice", "open"), ("bob", "open"), ("alice", "checked_out")], 1):
            self.store.save_cart(Cart(f"cart-00000{n}", user, status=status))
        self.assertEqual([c.cart_id for c in self.store.list_carts(account_id="alice")], ["cart-000001", "cart-000003"])
        self.assertEqual([c.cart_id for c in self.store.list_carts(status="open")], ["cart-000001", "cart-000002"])
        self.assertEqual(len(self.store.list_carts()), 3)

    def test_orders(self):
        self.store.save_order(make_order(order_id="ord-000002", account_id="bob"))
        self.store.save_order(make_order(order_id="ord-000001"))
        self.assertEqual([o.order_id for o in self.store.list_orders()], ["ord-000001", "ord-000002"])
        self.assertEqual([o.order_id for o in self.store.list_orders(account_id="bob")], ["ord-000002"])
        with self.assertRaises(NotFound):
            self.store.load_order("ord-000009")

    def test_next_id(self):
        self.assertEqual(self.store.next_id("cart"), "cart-000001")
        self.assertEqual(self.store.next_id("cart"), "cart-000002")
        self.assertEqual(self.store.next_id("order"), "ord-000001")


    def test_records_before_1_7(self):
        legacy_order = make_order(order_id="ord-000001", account_id="bob").to_dict()
        legacy_order["user_id"] = legacy_order.pop("account_id")
        legacy_cart = {"cart_id": "cart-000001", "user_id": "bob", "lines": [{"sku": "TEA-01", "quantity": 1}]}
        self.write_legacy("orders", "ord-000001", legacy_order)
        self.write_legacy("carts", "cart-000001", legacy_cart)
        self.assertEqual([o.order_id for o in self.store.list_orders(account_id="bob")], ["ord-000001"])
        self.assertEqual([c.cart_id for c in self.store.list_carts(account_id="bob")], ["cart-000001"])
        self.assertEqual(self.store.load_cart("cart-000001").account_id, "bob")


class MemoryStoreTest(StoreContract, unittest.TestCase):
    def make_store(self):
        return MemoryStore()

    def write_legacy(self, collection, key, row):
        self.store.import_raw(collection, [row])


class JsonStoreTest(StoreContract, unittest.TestCase):
    def make_store(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        return JsonStore(Path(self._tmp.name))

    def write_legacy(self, collection, key, row):
        path = Path(self._tmp.name) / f"{collection}.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        data[key] = row
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_files_are_json_and_no_temp_files_left(self):
        self.store.save_cart(Cart("cart-000001", "alice"))
        root = Path(self._tmp.name)
        data = json.loads((root / "carts.json").read_text(encoding="utf-8"))
        self.assertEqual(data["cart-000001"]["account_id"], "alice")
        self.assertEqual(sorted(p.name for p in root.iterdir() if p.suffix == ".tmp"), [])

    def test_ids_survive_a_new_store(self):
        self.store.next_id("order")
        self.assertEqual(JsonStore(Path(self._tmp.name)).next_id("order"), "ord-000002")


if __name__ == "__main__":
    unittest.main()
