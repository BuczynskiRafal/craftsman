import unittest

from paystream import invoices, posting
from paystream.models import InvoiceLine, Payment, Refund
from tests.helpers import D, fixture


class PostingTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.store = self.fx.store
        self.customer = self.fx.customer(region="GB")

    def _invoice(self, lines, coupon=None):
        invoice = invoices.new_invoice(self.store, self.customer.id, None, lines)
        invoices.compute_totals(invoice, coupon)
        return invoice

    def test_invoice_legs_balance_with_discount(self):
        from paystream.coupons import Coupon

        invoice = self._invoice(
            [InvoiceLine("Pro", 29.0), InvoiceLine("Seat", 4.99, kind="addon"), InvoiceLine("Setup", 49.0, kind="setup")],
            Coupon("A", percent_off=10),
        )
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        self.assertEqual(entry.total_debits(), entry.total_credits())
        ledger = self.store.ledger
        self.assertEqual(ledger.balance("revenue:setup"), 49.0)
        self.assertEqual(ledger.balance("revenue:addons"), 4.99)
        self.assertEqual(ledger.balance("discounts"), invoice.discount)
        self.assertEqual(ledger.balance("tax_payable:GB"), invoice.tax)

    def test_negative_line_becomes_debit(self):
        invoice = self._invoice([InvoiceLine("Unused", -10.0, kind="proration"), InvoiceLine("New", 25.0, kind="proration")])
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        revenue = [leg for leg in entry.legs if leg.account == "revenue:subscriptions"]
        self.assertEqual([(leg.debit, leg.credit) for leg in revenue], [(10.0, 0.0), (0.0, 25.0)])

    def test_payment_with_overpayment(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 20.0, D(2024, 3, 2))
        posting.post_payment(self.store.ledger, self.store.ids, payment, overpaid=5.0)
        self.assertEqual(self.store.ledger.balance("cash"), 25.0)
        self.assertEqual(self.store.ledger.balance("customer_credit"), 5.0)
        self.assertEqual(self.store.ledger.balance("accounts_receivable"), -20.0)

    def test_payment_from_balance(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 20.0, D(2024, 3, 2), method="balance")
        posting.post_payment(self.store.ledger, self.store.ids, payment)
        self.assertEqual(self.store.ledger.balance("customer_credit"), -20.0)
        self.assertEqual(self.store.ledger.balance("cash"), 0.0)

    def test_refund_and_account_credit(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 20.0, D(2024, 3, 2))
        posting.post_refund(self.store.ledger, self.store.ids, Refund("ref_1", "pay_1", 7.5, D(2024, 3, 3)), payment)
        self.assertEqual(self.store.ledger.balance("refunds"), 7.5)
        posting.post_account_credit(self.store.ledger, self.store.ids, self.customer, 3.0, D(2024, 3, 3), "goodwill")
        self.assertEqual(self.store.ledger.balance("customer_credit"), 3.0)
        self.assertTrue(self.store.ledger.is_balanced())


if __name__ == "__main__":
    unittest.main()
