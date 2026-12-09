import unittest

from paystream import invoices, payments
from paystream.errors import InvalidAmount, PaymentDeclined, StateError
from paystream.models import InvoiceLine
from tests.helpers import D, fixture


class PaymentsTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _open_invoice(self, customer, amount=29.0):
        invoice = invoices.new_invoice(self.store, customer.id, None, [InvoiceLine("Pro", amount)])
        invoices.compute_totals(invoice)
        return invoices.finalize(self.store, invoice, D(2024, 3, 1), 14)

    def test_partial_then_full(self):
        invoice = self._open_invoice(self.fx.customer())
        payments.record_payment(self.store, invoice, 10.0, D(2024, 3, 2), "bank")
        self.assertEqual((invoice.paid, invoice.amount_due, invoice.status), (10.0, 19.0, "open"))
        payments.record_payment(self.store, invoice, 19.0, D(2024, 3, 3), "bank")
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(self.store.ledger.balance("accounts_receivable"), 0.0)
        self.assertEqual(payments.paid_total(self.store, invoice.id), 29.0)

    def test_overpayment_becomes_credit(self):
        customer = self.fx.customer()
        invoice = self._open_invoice(customer)
        payment = payments.record_payment(self.store, invoice, 30.5, D(2024, 3, 2), "bank")
        self.assertEqual(payment.amount, 29.0)
        self.assertEqual(customer.balance, 1.5)
        self.assertEqual(self.store.ledger.balance("customer_credit"), 1.5)

    def test_rejects(self):
        invoice = self._open_invoice(self.fx.customer())
        with self.assertRaises(InvalidAmount):
            payments.record_payment(self.store, invoice, 0, D(2024, 3, 2))
        payments.record_payment(self.store, invoice, 29.0, D(2024, 3, 2))
        with self.assertRaises(StateError):
            payments.record_payment(self.store, invoice, 1.0, D(2024, 3, 2))

    def test_apply_customer_balance(self):
        customer = self.fx.customer(balance=10.0)
        invoice = self._open_invoice(customer)
        payment = payments.apply_customer_balance(self.store, invoice, D(2024, 3, 1))
        self.assertEqual((payment.amount, payment.method), (10.0, "balance"))
        self.assertEqual(customer.balance, 0.0)
        self.assertEqual(invoice.amount_due, 19.0)
        self.assertIsNone(payments.apply_customer_balance(self.store, invoice, D(2024, 3, 1)))

    def test_balance_larger_than_invoice(self):
        customer = self.fx.customer(balance=50.0)
        invoice = self._open_invoice(customer)
        payments.apply_customer_balance(self.store, invoice, D(2024, 3, 1))
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(customer.balance, 21.0)

    def test_collect_charges_the_card(self):
        invoice = self._open_invoice(self.fx.customer(card="card_42"))
        payment = payments.collect(self.store, self.fx.gateway, invoice, D(2024, 3, 2))
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(payment.reference, "ch_00001")
        path, payload = self.fx.transport.requests[0]
        self.assertEqual((path, payload["customer"], payload["currency"]), ("/v1/charges", "card_42", "usd"))

    def test_collect_declined_records_nothing(self):
        invoice = self._open_invoice(self.fx.customer(card="decline_me"))
        with self.assertRaises(PaymentDeclined):
            payments.collect(self.store, self.fx.gateway, invoice, D(2024, 3, 2))
        self.assertEqual(invoice.paid, 0.0)
        self.assertEqual(self.store.payments, {})

    def test_collect_without_card(self):
        invoice = self._open_invoice(self.fx.customer(card=""))
        with self.assertRaises(StateError):
            payments.collect(self.store, self.fx.gateway, invoice, D(2024, 3, 2))


if __name__ == "__main__":
    unittest.main()
