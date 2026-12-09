import unittest

from paystream import invoices, payments, refunds
from paystream.errors import InvalidAmount, StateError, ValidationError
from paystream.models import InvoiceLine
from tests.helpers import D, fixture


class RefundsTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store

    def _paid(self, method="card", balance=0.0):
        customer = self.fx.customer(balance=balance)
        invoice = invoices.new_invoice(self.store, customer.id, None, [InvoiceLine("Pro", 29.0)])
        invoices.compute_totals(invoice)
        invoices.finalize(self.store, invoice, D(2024, 3, 1), 14)
        if method == "card":
            return payments.collect(self.store, self.fx.gateway, invoice, D(2024, 3, 1))
        if method == "balance":
            return payments.apply_customer_balance(self.store, invoice, D(2024, 3, 1))
        return payments.record_payment(self.store, invoice, 29.0, D(2024, 3, 1), method)

    def test_card_refund_goes_through_gateway(self):
        payment = self._paid()
        refund = refunds.refund_payment(self.store, self.fx.gateway, payment, 10.0, D(2024, 3, 5), "unhappy")
        self.assertEqual(refund.gateway_ref, "re_00001")
        self.assertEqual(payment.refunded, 10.0)
        self.assertEqual(refunds.refundable(payment), 19.0)
        self.assertEqual(self.store.ledger.balance("refunds"), 10.0)
        self.assertEqual(self.store.ledger.balance("cash"), 19.0)

    def test_cannot_refund_more_than_left(self):
        payment = self._paid()
        refunds.refund_payment(self.store, self.fx.gateway, payment, 20.0, D(2024, 3, 5))
        with self.assertRaises(ValidationError):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 9.01, D(2024, 3, 5))

    def test_bank_refund_is_only_recorded(self):
        payment = self._paid("bank")
        refund = refunds.refund_payment(self.store, self.fx.gateway, payment, 29.0, D(2024, 3, 5))
        self.assertEqual(refund.gateway_ref, "")
        self.assertEqual(self.fx.transport.requests, [])

    def test_balance_payment_cannot_be_refunded(self):
        payment = self._paid("balance", balance=29.0)
        with self.assertRaises(StateError):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 1.0, D(2024, 3, 5))

    def test_non_positive(self):
        payment = self._paid()
        with self.assertRaises(InvalidAmount):
            refunds.refund_payment(self.store, self.fx.gateway, payment, 0.0, D(2024, 3, 5))


if __name__ == "__main__":
    unittest.main()
