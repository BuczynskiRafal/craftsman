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
        customer = self.fx.customer(region="US-CA", balance=1250)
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

    def test_writes_format_2(self):
        self._populate()
        self.fx.store.save()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 2)
        self.assertEqual(data["invoices"][0]["total"], 15873)
        self.assertEqual(data["credit_notes"], [])

    def test_open_invoices_oldest_first(self):
        customer = self.fx.customer()
        for day in (D(2024, 3, 5), D(2024, 3, 1), D(2024, 3, 3)):
            subscriptions.subscribe(self.fx.store, self.fx.catalog, self.fx.settings, customer.id, "team", day)
        dues = [inv.due_on for inv in self.fx.store.open_invoices(customer.id)]
        self.assertEqual(dues, sorted(dues))


V1_DOCUMENT = {
    "version": 1,
    "customers": [{"id": "cus_0001", "name": "Ada", "email": "ada@example.com", "region": "US-CA",
                   "credit": 0.0, "gateway_ref": "card_ok", "created_on": "2023-11-02"}],
    "subscriptions": [{"id": "sub_0001", "customer_id": "cus_0001", "plan_code": "pro", "status": "active",
                       "period_start": "2024-02-01", "period_end": "2024-03-01", "anchor_day": 1}],
    "invoices": [{
        "id": "inv_0001", "customer_id": "cus_0001", "subscription_id": "sub_0001", "status": "open",
        "number": "2024-000001", "lines": [{"description": "Pro x 1", "amount": 29.0, "unit_price": 29.0}],
        "subtotal": 29.0, "discount": 0.0, "tax": 2.1, "total": 31.1, "paid": 10.05, "tax_region": "US-CA",
        "tax_rate": 7.25, "issued_on": "2024-02-01", "due_on": "2024-02-15",
    }],
    "payments": [{"id": "pay_0001", "invoice_id": "inv_0001", "customer_id": "cus_0001", "amount": 10.05,
                  "received_on": "2024-02-03", "method": "bank", "refunded": 0.0}],
    "refunds": [],
    "ledger": {"locked_before": None, "entries": [
        {"id": "je_0001", "on": "2024-02-01", "memo": "invoice 2024-000001", "ref": "inv_0001", "legs": [
            {"account": "accounts_receivable", "debit": 31.1, "credit": 0.0},
            {"account": "revenue:subscriptions", "debit": 0.0, "credit": 29.0},
            {"account": "tax_payable:US-CA", "debit": 0.0, "credit": 2.1}]},
        {"id": "je_0002", "on": "2024-02-03", "memo": "payment pay_0001", "ref": "inv_0001", "legs": [
            {"account": "cash", "debit": 10.05, "credit": 0.0},
            {"account": "accounts_receivable", "debit": 0.0, "credit": 10.05}]},
    ]},
    "counters": {"customer": 1, "subscription": 1, "invoice": 1, "payment": 1, "entry": 2,
                 "invoice_number:2024": 1},
}


class FormatOneTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.path = self.fx.store.path
        self.path.write_text(json.dumps(V1_DOCUMENT), encoding="utf-8")

    def test_amounts_become_cents(self):
        store = Store.load(self.path)
        invoice = store.invoice("inv_0001")
        self.assertEqual((invoice.subtotal, invoice.tax, invoice.total, invoice.paid), (2900, 210, 3110, 1005))
        self.assertEqual((invoice.lines[0].amount, invoice.lines[0].unit_price), (2900, 2900))
        self.assertEqual(invoice.amount_due, 2105)
        self.assertEqual(store.payment("pay_0001").amount, 1005)

    def test_ledger_legs_become_signed(self):
        store = Store.load(self.path)
        self.assertEqual(store.ledger.balance("accounts_receivable"), 2105)
        self.assertEqual(store.ledger.balance("revenue:subscriptions"), -2900)
        self.assertTrue(store.ledger.is_balanced())

    def test_saved_again_as_format_2(self):
        store = Store.load(self.path)
        store.save()
        again = Store.load(self.path)
        self.assertEqual(again.invoice("inv_0001").total, 3110)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["version"], 2)

    def test_the_input_document_is_not_modified(self):
        from paystream.store import upgrade_v1

        original = json.loads(json.dumps(V1_DOCUMENT))
        upgrade_v1(original)
        self.assertEqual(original, V1_DOCUMENT)


if __name__ == "__main__":
    unittest.main()
