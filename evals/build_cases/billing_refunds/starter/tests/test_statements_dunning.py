import unittest
from datetime import timedelta

from billing.dunning import overdue_invoices
from billing.statements import customer_statement

from tests.support import T0, issued_invoice, paid_invoice, world


class StatementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_paid_and_open_rows(self) -> None:
        paid = paid_invoice(self.w)
        self.w.clock.advance(days=1)
        open_ = issued_invoice(self.w)
        statement = customer_statement(self.svc, self.w.customer_id)
        self.assertEqual([r.invoice_id for r in statement.rows], [paid.invoice_id, open_.invoice_id])
        self.assertEqual(statement.row(paid.invoice_id).balance_due_cents, 0)
        self.assertEqual(statement.balance_due_cents, open_.total_cents)

    def test_drafts_and_voids_hidden(self) -> None:
        self.svc.create_invoice(self.w.customer_id, [{"product": "pro", "unit_price_cents": 100}])
        voided = issued_invoice(self.w)
        self.svc.void_invoice(voided.invoice_id, "dup")
        self.assertEqual(customer_statement(self.svc, self.w.customer_id).rows, [])


class DunningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_overdue_after_due_date(self) -> None:
        invoice = issued_invoice(self.w, due_days=10)
        self.assertEqual(overdue_invoices(self.svc, T0 + timedelta(days=10)), [])
        (item,) = overdue_invoices(self.svc, T0 + timedelta(days=12))
        self.assertEqual(item.invoice_id, invoice.invoice_id)
        self.assertEqual(item.days_overdue, 2)
        self.assertEqual(item.balance_due_cents, 19797)

    def test_grace_days(self) -> None:
        issued_invoice(self.w, due_days=10)
        self.assertEqual(overdue_invoices(self.svc, T0 + timedelta(days=12), grace_days=5), [])

    def test_partially_paid_shows_rest(self) -> None:
        invoice = issued_invoice(self.w, due_days=10)
        self.svc.record_payment(invoice.invoice_id, 797, currency="USD", idempotency_key="p")
        (item,) = overdue_invoices(self.svc, T0 + timedelta(days=40))
        self.assertEqual(item.balance_due_cents, 19000)

    def test_paid_not_overdue(self) -> None:
        paid_invoice(self.w)
        self.assertEqual(overdue_invoices(self.svc, T0 + timedelta(days=400)), [])


if __name__ == "__main__":
    unittest.main()
