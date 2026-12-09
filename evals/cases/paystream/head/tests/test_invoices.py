import unittest

from paystream import invoices
from paystream.coupons import Coupon
from paystream.errors import StateError, ValidationError
from paystream.models import InvoiceLine
from paystream.periods import Period
from tests.helpers import D, fixture

APRIL = Period(D(2024, 4, 1), D(2024, 5, 1))


class TotalsTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)

    def _invoice(self, region, *amounts, taxable=True):
        customer = self.fx.customer(region=region)
        lines = [InvoiceLine(f"line {n}", a, taxable=taxable) for n, a in enumerate(amounts)]
        return invoices.new_invoice(self.fx.store, customer.id, None, lines)

    def test_no_tax_region(self):
        invoice = invoices.compute_totals(self._invoice("US-OR", 2900))
        self.assertEqual((invoice.subtotal, invoice.tax, invoice.total), (2900, 0, 2900))

    def test_tax_on_single_line(self):
        invoice = invoices.compute_totals(self._invoice("US-CA", 2900))
        self.assertEqual(invoice.tax_rate, 7.25)
        self.assertEqual((invoice.tax, invoice.total), (210, 3110))

    def test_percent_coupon_and_tax(self):
        invoice = invoices.compute_totals(self._invoice("GB", 2900, 499), Coupon("LAUNCH25", percent_off=25))
        self.assertEqual(invoice.subtotal, 3399)
        self.assertEqual(invoice.discount, 850)
        self.assertEqual(invoice.line_nets(), [2175, 374])
        self.assertEqual(invoice.tax, 510)
        self.assertEqual(invoice.total, 3059)
        self.assertEqual(invoice.coupon_code, "LAUNCH25")

    def test_untaxed_lines_are_left_out(self):
        invoice = self._invoice("GB", 1000)
        invoice.lines.append(InvoiceLine("goodwill", -200, kind="adjustment", taxable=False))
        invoices.compute_totals(invoice)
        self.assertEqual((invoice.subtotal, invoice.tax, invoice.total), (800, 200, 1000))

    def test_totals_are_integers(self):
        invoice = invoices.compute_totals(self._invoice("US-NY", 1999), Coupon("A", percent_off=15))
        for value in (invoice.subtotal, invoice.discount, invoice.tax, invoice.total):
            self.assertIsInstance(value, int)
        self.assertEqual((invoice.discount, invoice.tax, invoice.total), (300, 151, 1850))

    def test_empty_invoice_rejected(self):
        customer = self.fx.customer()
        with self.assertRaises(ValidationError):
            invoices.new_invoice(self.fx.store, customer.id, None, [])


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.fx = fixture(self)
        self.customer = self.fx.customer(region="US-CA")

    def _draft(self, amount=2900):
        invoice = invoices.new_invoice(self.fx.store, self.customer.id, None, [InvoiceLine("Pro", amount)])
        return invoices.compute_totals(invoice)

    def test_finalize_numbers_posts_and_opens(self):
        invoice = invoices.finalize(self.fx.store, self._draft(), D(2024, 3, 1), 14)
        self.assertEqual(invoice.number, "2024-000001")
        self.assertEqual(invoice.due_on, D(2024, 3, 15))
        self.assertEqual(invoice.status, "open")
        ledger = self.fx.store.ledger
        self.assertEqual(ledger.balance("accounts_receivable"), 3110)
        self.assertEqual(ledger.balance("revenue:subscriptions"), -2900)
        self.assertEqual(ledger.balance("tax_payable:US-CA"), -210)
        with self.assertRaises(StateError):
            invoices.finalize(self.fx.store, invoice, D(2024, 3, 1), 14)

    def test_zero_invoice_is_paid(self):
        draft = self._draft()
        draft.lines[0].amount = 0
        invoices.compute_totals(draft)
        invoice = invoices.finalize(self.fx.store, draft, D(2024, 3, 1), 14)
        self.assertEqual(invoice.status, "paid")

    def test_void_reverses(self):
        invoice = invoices.finalize(self.fx.store, self._draft(), D(2024, 3, 1), 14)
        invoices.void(self.fx.store, invoice, D(2024, 3, 2))
        self.assertEqual(invoice.status, "void")
        self.assertEqual(self.fx.store.ledger.balance("accounts_receivable"), 0)
        self.assertEqual(self.fx.store.ledger.balance("tax_payable:US-CA"), 0)
        with self.assertRaises(StateError):
            invoices.void(self.fx.store, invoice, D(2024, 3, 2))

    def test_summary(self):
        invoice = invoices.finalize(self.fx.store, self._draft(), D(2024, 3, 1), 14)
        pairs = dict(invoices.summary(invoice))
        self.assertEqual(pairs["total"], "$31.10")
        self.assertEqual(pairs["tax US-CA 7.25%"], "$2.10")


class RenewalInvoiceTest(unittest.TestCase):
    def test_lines_and_coupon_use(self):
        fx = fixture(self)
        customer = fx.customer()
        from paystream.models import Subscription

        sub = Subscription("sub_x", customer.id, "pro", "active", APRIL.start, APRIL.end, quantity=2,
                           addons={"extra-seat": 3, "audit-log": 0}, coupon_code="WELCOME10")
        invoice = invoices.build_renewal(fx.store, fx.catalog, sub, APRIL)
        self.assertEqual([line.amount for line in invoice.lines], [5800, 1497])
        self.assertEqual(invoice.discount, 730)
        self.assertEqual(sub.coupon_uses, 1)
        again = invoices.build_renewal(fx.store, fx.catalog, sub, APRIL)
        self.assertEqual(again.discount, 0)


if __name__ == "__main__":
    unittest.main()
