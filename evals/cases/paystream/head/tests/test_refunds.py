import unittest

from paystream import credit_notes, invoices, payments, refunds
from paystream.errors import InvalidAmount, StateError, ValidationError
from paystream.models import InvoiceLine
from tests.helpers import D, fixture


class RefundsTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _paid(self, method="card", balance=0):
        customer = self.fx.customer(balance=balance)
        invoice = invoices.new_invoice(self.store, customer.id, None, [InvoiceLine("Pro", 2900)])
        invoices.compute_totals(invoice)
        invoices.finalize(self.store, invoice, D(2024, 3, 1), 14)
        if method == "card":
            return payments.collect(self.store, self.fx.gateway, invoice, D(2024, 3, 1))
        if method == "balance":
            return payments.apply_customer_balance(self.store, invoice, D(2024, 3, 1))
        return payments.record_payment(self.store, invoice, 2900, D(2024, 3, 1), method)

    def test_card_refund_goes_through_gateway(self):
        payment = self._paid()
        refund = refunds.refund_payment(self.store, self.fx.gateway, payment, 1000, D(2024, 3, 5), "unhappy")
        self.assertEqual(refund.gateway_ref, "re_00001")
        self.assertEqual(payment.refunded, 1000)
        self.assertEqual(refunds.refundable(payment), 1900)
        self.assertEqual(self.store.ledger.balance("refunds"), 1000)
        self.assertEqual(self.store.ledger.balance("cash"), 1900)

    def test_cannot_refund_more_than_left(self):
        payment = self._paid()
        refunds.refund_payment(self.store, self.fx.gateway, payment, 2000, D(2024, 3, 5))
        with self.assertRaises(ValidationError):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 901, D(2024, 3, 5))

    def test_bank_refund_is_only_recorded(self):
        payment = self._paid("bank")
        refund = refunds.refund_payment(self.store, self.fx.gateway, payment, 2900, D(2024, 3, 5))
        self.assertEqual(refund.gateway_ref, "")
        self.assertEqual(self.fx.transport.requests, [])

    def test_credited_part_cannot_be_refunded(self):
        payment = self._paid("bank")
        invoice = self.store.invoice(payment.invoice_id)
        credit_notes.issue(self.store, invoice, 0, 2000, D(2024, 3, 4), "outage")
        with self.assertRaisesRegex(ValidationError, "has \\$9.00 left to give back"):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 901, D(2024, 3, 5))
        refunds.refund_payment(self.store, self.fx.gateway, payment, 900, D(2024, 3, 5))
        self.assertEqual(credit_notes.creditable(self.store, invoice), 0)

    def test_balance_payment_cannot_be_refunded(self):
        payment = self._paid("balance", balance=2900)
        with self.assertRaises(StateError):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 100, D(2024, 3, 5))

    def test_non_positive(self):
        payment = self._paid()
        with self.assertRaises(InvalidAmount):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 0, D(2024, 3, 5))


if __name__ == "__main__":
    unittest.main()
