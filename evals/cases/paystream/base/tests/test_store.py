import json
import os
import unittest
from unittest import mock

from paystream import subscriptions
from paystream.errors import NotFound, StoreError
from paystream.store import Store
from tests.helpers import D, fixture


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.path = self.fx.store.path

    def _populate(self):
        customer = self.fx.customer(region="US-CA", balance=12.5)
        sub, invoice = subscriptions.subscribe(
            self.fx.store, self.fx.catalog, self.fx.settings, customer.id, "team", D(2024, 3, 1)
        )
        return customer, sub, invoice

    def test_round_trip(self):
        customer, sub, invoice = self._populate()
        self.fx.store.save()
        again = Store.load(self.path)
        self.assertEqual(again.customer(customer.id), customer)
        self.assertEqual(again.subscription(sub.id), sub)
        self.assertEqual(again.invoice(invoice.id).to_dict(), invoice.to_dict())
        self.assertEqual(again.invoice(invoice.number).id, invoice.id)
        self.assertEqual(again.ledger.balance("accounts_receivable"), self.fx.store.ledger.balance("accounts_receivable"))
        self.assertEqual(again.ids.next("invoice"), "inv_0002")

    def test_missing_file_is_empty(self):
        store = Store.load(self.fx.dir / "nothing.json")
        self.assertEqual(store.customers, {})
        with self.assertRaises(NotFound):
            store.invoice("inv_0001")

    def test_corrupt_and_newer(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StoreError):
            Store.load(self.path)
        self.path.write_text(json.dumps({"version": 99}), encoding="utf-8")
        with self.assertRaises(StoreError):
            Store.load(self.path)
        self.path.write_text(json.dumps({"customers": [{"id": "cus_1"}]}), encoding="utf-8")
        with self.assertRaises(StoreError):
            Store.load(self.path)

    def test_failed_save_keeps_old_file(self):
        self._populate()
        self.fx.store.save()
        before = self.path.read_text(encoding="utf-8")
        self.fx.customer(name="Grace")
        with mock.patch("paystream.store.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.fx.store.save()
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        self.assertEqual([p for p in os.listdir(self.fx.dir) if p.endswith(".tmp")], [])

    def test_open_invoices_oldest_first(self):
        customer = self.fx.customer()
        for day in (D(2024, 3, 5), D(2024, 3, 1), D(2024, 3, 3)):
            subscriptions.subscribe(self.fx.store, self.fx.catalog, self.fx.settings, customer.id, "team", day)
        dues = [inv.due_on for inv in self.fx.store.open_invoices(customer.id)]
        self.assertEqual(dues, sorted(dues))


if __name__ == "__main__":
    unittest.main()
