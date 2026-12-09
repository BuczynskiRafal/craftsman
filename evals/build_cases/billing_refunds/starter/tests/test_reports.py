import unittest

from billing import InvariantViolation, LedgerEntry, Posting
from billing.clock import month_bounds
from billing.reports import render, revenue_report

from tests.support import T0, issued_invoice, paid_invoice, world


class RevenueReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def report(self, month=3):
        return revenue_report(self.svc, *month_bounds(2031, month))

    def test_per_product_and_tax(self) -> None:
        paid_invoice(self.w)
        report = self.report()
        self.assertEqual({p: r.sales_cents for p, r in report.products.items()}, {"book": 1999, "pro": 9999, "setup": 4999})
        self.assertEqual({c: r.collected_cents for c, r in report.tax.items()}, {"books": 100, "reduced": 400, "standard": 2300})
        self.assertEqual(report.products["pro"].adjustments_cents, 0)

    def test_void_shows_as_adjustment_in_its_month(self) -> None:
        invoice = issued_invoice(self.w)
        self.w.clock.advance(days=30)  # April 1st
        self.svc.void_invoice(invoice.invoice_id, "cancelled")
        march, april = self.report(3), self.report(4)
        self.assertEqual(march.net_revenue_cents, 16997)
        self.assertEqual(march.invoices_issued, 0)  # voided invoices are not counted
        self.assertEqual(april.net_revenue_cents, -16997)
        self.assertEqual(april.products["pro"].adjustments_cents, 9999)
        self.assertEqual(april.net_tax_cents, -2800)

    def test_cash_in_by_month(self) -> None:
        invoice = issued_invoice(self.w)
        self.w.clock.advance(days=30)
        self.svc.record_payment(invoice.invoice_id, 1000, currency="USD", idempotency_key="p")
        self.assertEqual(self.report(3).cash_in_cents, 0)
        self.assertEqual(self.report(4).cash_in_cents, 1000)
        self.assertEqual(self.report(4).net_cash_cents, 1000)

    def test_other_currency_ignored(self) -> None:
        paid_invoice(self.w)
        self.assertEqual(revenue_report(self.svc, *month_bounds(2031, 3), currency="eur").net_revenue_cents, 0)

    def test_unbalanced_books_refused(self) -> None:
        paid_invoice(self.w)
        self.svc.store.ledger.append(
            LedgerEntry("le_bad", T0, "manual", "USD", (Posting("cash", debit_cents=1), Posting("receivable", credit_cents=2)))
        )
        with self.assertRaises(InvariantViolation):
            self.report()

    def test_render(self) -> None:
        paid_invoice(self.w)
        text = render(self.report())
        self.assertIn("net revenue 169.97 USD", text)
        self.assertIn("invoices issued 1", text)


if __name__ == "__main__":
    unittest.main()
