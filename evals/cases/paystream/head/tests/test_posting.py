import unittest

from paystream import invoices, posting
from paystream.coupons import Coupon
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
        invoice = self._invoice(
            [InvoiceLine("Pro", 2900), InvoiceLine("Seat", 499, kind="addon"), InvoiceLine("Setup", 4900, kind="setup")],
            Coupon("A", percent_off=10),
        )
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        self.assertEqual(entry.total_debits(), entry.total_credits())
        ledger = self.store.ledger
        self.assertEqual(ledger.balance("revenue:setup"), -4900)
        self.assertEqual(ledger.balance("revenue:addons"), -499)
        self.assertEqual(ledger.balance("discounts"), invoice.discount)
        self.assertEqual(ledger.balance("tax_payable:GB"), -invoice.tax)
        self.assertEqual(ledger.balance("accounts_receivable"), invoice.total)

    def test_tax_is_booked_per_line(self):
        invoice = self._invoice([InvoiceLine("Pro", 2900), InvoiceLine("Setup", 4900, kind="setup")])
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        tax_legs = [leg.amount for leg in entry.legs if leg.account == "tax_payable:GB"]
        self.assertEqual(tax_legs, [-580, -980])

    def test_untaxed_line_books_no_tax(self):
        invoice = self._invoice([InvoiceLine("Pro", 2900), InvoiceLine("Goodwill", -500, kind="adjustment", taxable=False)])
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        self.assertEqual([leg.amount for leg in entry.legs if leg.account.startswith("tax")], [-580])
        self.assertEqual(self.store.ledger.balance("revenue:adjustments"), 500)

    def test_negative_line_becomes_debit(self):
        invoice = self._invoice([InvoiceLine("Unused", -1000, kind="proration"), InvoiceLine("New", 2500, kind="proration")])
        entry = posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        revenue = [leg.amount for leg in entry.legs if leg.account == "revenue:subscriptions"]
        self.assertEqual(revenue, [1000, -2500])

    def test_void_reverses_every_leg(self):
        invoice = self._invoice([InvoiceLine("Pro", 2900)])
        posting.post_invoice(self.store.ledger, self.store.ids, invoice, D(2024, 3, 1))
        posting.post_void(self.store.ledger, self.store.ids, invoice, D(2024, 3, 2))
        self.assertEqual(self.store.ledger.balances(), {"accounts_receivable": 0, "revenue:subscriptions": 0,
                                                        "tax_payable:GB": 0})

    def test_payment_with_overpayment(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 2000, D(2024, 3, 2))
        posting.post_payment(self.store.ledger, self.store.ids, payment, overpaid=500)
        self.assertEqual(self.store.ledger.balance("cash"), 2500)
        self.assertEqual(self.store.ledger.balance("customer_credit"), -500)
        self.assertEqual(self.store.ledger.balance("accounts_receivable"), -2000)

    def test_payment_from_balance(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 2000, D(2024, 3, 2), method="balance")
        posting.post_payment(self.store.ledger, self.store.ids, payment)
        self.assertEqual(self.store.ledger.balance("customer_credit"), 2000)
        self.assertEqual(self.store.ledger.balances("cash"), {})

    def test_refund_and_account_credit(self):
        payment = Payment("pay_1", "inv_1", self.customer.id, 2000, D(2024, 3, 2))
        posting.post_refund(self.store.ledger, self.store.ids, Refund("ref_1", "pay_1", 750, D(2024, 3, 3)), payment)
        self.assertEqual(self.store.ledger.balance("refunds"), 750)
        posting.post_account_credit(self.store.ledger, self.store.ids, self.customer, 300, D(2024, 3, 3), "goodwill")
        self.assertEqual(self.store.ledger.balance("customer_credit"), -300)
        self.assertTrue(self.store.ledger.is_balanced())


if __name__ == "__main__":
    unittest.main()
