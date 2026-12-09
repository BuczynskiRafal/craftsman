import json
import tempfile
import threading
import unittest
from pathlib import Path

from shopcart.errors import NotFound, OutOfStock, ValidationError
from shopcart.inventory import Inventory


class InventoryTest(unittest.TestCase):
    def test_reserve_commit(self):
        inv = Inventory({"TEA-01": 5})
        inv.reserve("cart-1", {"TEA-01": 3})
        self.assertEqual(inv.available("TEA-01"), 2)
        self.assertEqual(inv.reserved("TEA-01"), 3)
        self.assertEqual(inv.commit("cart-1"), {"TEA-01": 3})
        self.assertEqual(inv.on_hand("TEA-01"), 2)
        self.assertEqual(inv.available("TEA-01"), 2)

    def test_all_or_nothing(self):
        inv = Inventory({"TEA-01": 5, "MUG-RED": 1})
        with self.assertRaises(OutOfStock) as caught:
            inv.reserve("cart-1", {"TEA-01": 2, "MUG-RED": 2})
        self.assertEqual((caught.exception.sku, caught.exception.available), ("MUG-RED", 1))
        self.assertEqual(inv.available("TEA-01"), 5)

    def test_reserving_again_replaces(self):
        inv = Inventory({"TEA-01": 5})
        inv.reserve("cart-1", {"TEA-01": 4})
        inv.reserve("cart-1", {"TEA-01": 5})
        self.assertEqual(inv.available("TEA-01"), 0)
        with self.assertRaises(OutOfStock):
            inv.reserve("cart-2", {"TEA-01": 1})

    def test_release_and_unknown_commit(self):
        inv = Inventory({"TEA-01": 5})
        inv.reserve("cart-1", {"TEA-01": 4})
        inv.release("cart-1")
        self.assertEqual(inv.available("TEA-01"), 5)
        with self.assertRaises(NotFound):
            inv.commit("cart-1")

    def test_restock(self):
        inv = Inventory({"TEA-01": 1})
        inv.restock({"tea-01": 2, "MUG-RED": 1})
        self.assertEqual(inv.snapshot(), {"TEA-01": 3, "MUG-RED": 1})

    def test_negative_level(self):
        with self.assertRaises(ValidationError):
            Inventory({"TEA-01": -1})

    def test_concurrent_reservations_never_oversell(self):
        inv = Inventory({"POT-01": 5})
        won = []

        def attempt(n):
            try:
                inv.reserve(f"cart-{n}", {"POT-01": 1})
                won.append(n)
            except OutOfStock:
                pass

        threads = [threading.Thread(target=attempt, args=(n,)) for n in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(won), 5)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory.json"
            Inventory({"TEA-01": 3}).save(path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"TEA-01": 3})
            self.assertEqual(Inventory.load(path).on_hand("TEA-01"), 3)
            self.assertEqual(Inventory.load(Path(tmp) / "none.json").snapshot(), {})


if __name__ == "__main__":
    unittest.main()
