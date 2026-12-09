import unittest

from paystream import credit_notes, invoices, payments, refunds
from paystream.errors import InvalidAmount, StateError, ValidationError
from paystream.models import InvoiceLine
from paystream.store import Store
from tests.helpers import D, fixture


class CreditNotesTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store
        self.customer = self.fx.customer(region="GB")

    def _invoice(self, *lines):
        invoice = invoices.new_invoice(self.store, self.customer.id, None, list(lines) or [InvoiceLine("Pro", 2900)])
        invoices.compute_totals(invoice)
        return invoices.finalize(self.store, invoice, D(2024, 3, 1), 14)

    def _issue(self, invoice, amount, line=0, reason="service outage"):
        return credit_notes.issue(self.store, invoice, line, amount, D(2024, 3, 5), reason)

    def test_open_invoice_owes_less(self):
        invoice = self._invoice()
        note = self._issue(invoice, 1000)
        self.assertEqual(note.number, "CN-2024-000001")
        self.assertEqual((note.subtotal, note.tax, note.total), (1000, 200, 1200))
        self.assertEqual((note.applied, note.to_balance), (1200, 0))
        self.assertEqual(invoice.credited, 1200)
        self.assertEqual(invoice.amount_due, 3480 - 1200)
        self.assertEqual(invoice.status, "open")

    def test_credit_to_zero_marks_paid(self):
        invoice = self._invoice()
        payments.record_payment(self.store, invoice, 2280, D(2024, 3, 2), "bank")
        self._issue(invoice, 1000)
        self.assertEqual(invoice.amount_due, 0)
        self.assertEqual(invoice.status, "paid")

    def test_paid_invoice_credit_goes_to_balance(self):
        invoice = self._invoice()
        payments.record_payment(self.store, invoice, invoice.total, D(2024, 3, 2), "bank")
        note = self._issue(invoice, 2900)
        self.assertEqual((note.applied, note.to_balance), (0, 3480))
        self.assertEqual(self.customer.balance, 3480)
        self.assertEqual(invoice.credited, 0)
        self.assertEqual(invoice.status, "paid")

    def test_partly_paid_invoice_splits(self):
        invoice = self._invoice()
        payments.record_payment(self.store, invoice, 3000, D(2024, 3, 2), "bank")
        note = self._issue(invoice, 1000)
        self.assertEqual((note.applied, note.to_balance), (480, 720))
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(self.customer.balance, 720)

    def test_ledger_reverses_the_line(self):
        invoice = self._invoice(InvoiceLine("Pro", 2900), InvoiceLine("Setup", 4900, kind="setup"))
        self._issue(invoice, 4900, line=1)
        ledger = self.store.ledger
        self.assertEqual(ledger.balance("revenue:setup"), 0)
        self.assertEqual(ledger.balance("tax_payable:GB"), -580)
        self.assertEqual(ledger.balance("accounts_receivable"), 3480)
        self.assertTrue(ledger.is_balanced())

    def test_line_cannot_be_credited_twice(self):
        invoice = self._invoice()
        self._issue(invoice, 2000)
        with self.assertRaisesRegex(ValidationError, "has \\$9.00 left"):
            self._issue(invoice, 901)
        self._issue(invoice, 900)
        self.assertEqual(credit_notes.creditable(self.store, invoice), 0)

    def test_rejects(self):
        invoice = self._invoice()
        with self.assertRaises(InvalidAmount):
            self._issue(invoice, 0)
        with self.assertRaises(ValidationError):
            self._issue(invoice, 100, reason=" ")
        with self.assertRaises(ValidationError):
            self._issue(invoice, 100, line=3)
        draft = invoices.new_invoice(self.store, self.customer.id, None, [InvoiceLine("Pro", 2900)])
        with self.assertRaises(StateError):
            self._issue(draft, 100)

    def test_refunded_part_cannot_be_credited(self):
        invoice = self._invoice()
        payment = payments.record_payment(self.store, invoice, invoice.total, D(2024, 3, 2), "bank")
        refunds.refund_payment(self.store, self.fx.gateway, payment, 2280, D(2024, 3, 3))
        self.assertEqual(credit_notes.creditable(self.store, invoice), 1200)
        with self.assertRaisesRegex(ValidationError, "has \\$12.00 left to give back"):
            self._issue(invoice, 1001)
        note = self._issue(invoice, 1000)
        self.assertEqual(note.to_balance, 1200)
        self.assertEqual(self.customer.balance, 1200)

    def test_credited_invoice_cannot_be_voided(self):
        invoice = self._invoice()
        self._issue(invoice, 100)
        with self.assertRaises(StateError):
            invoices.void(self.store, invoice, D(2024, 3, 6))

    def test_saved_and_listed(self):
        invoice = self._invoice()
        note = self._issue(invoice, 500)
        self.store.save()
        again = Store.load(self.store.path)
        self.assertEqual(again.credit_note(note.number).to_dict(), note.to_dict())
        self.assertEqual(again.invoice(invoice.id).credited, 600)
        self.assertEqual([n.id for n in credit_notes.of_customer(again, self.customer.id)], [note.id])


if __name__ == "__main__":
    unittest.main()
