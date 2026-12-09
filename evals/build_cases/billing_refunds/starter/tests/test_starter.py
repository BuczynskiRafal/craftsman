"""End-to-end smoke tests for the public API."""

import unittest

from billing import InvoiceStatus, NotFound, ValidationError
from billing.clock import month_bounds
from billing.reports import revenue_report
from billing.statements import customer_statement

from tests.support import STANDARD_LINES, issued_invoice, paid_invoice, world


class StarterSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_issue_computes_tax_per_line(self) -> None:
        invoice = issued_invoice(self.w)
        self.assertEqual([line.net_cents for line in invoice.lines], [9999, 1999, 4999])
        self.assertEqual([line.tax_cents for line in invoice.lines], [2300, 100, 400])
        self.assertEqual(invoice.total_cents, 19797)
        self.assertEqual(invoice.status, InvoiceStatus.OPEN)

    def test_pay_in_full(self) -> None:
        invoice = paid_invoice(self.w)
        self.assertEqual(invoice.status, InvoiceStatus.PAID)
        self.assertEqual(invoice.balance_due_cents, 0)
        self.assertEqual(self.svc.ledger.balance("cash"), 19797)
        self.assertEqual(self.svc.ledger.balance("receivable"), 0)

    def test_report_for_the_month(self) -> None:
        paid_invoice(self.w)
        report = revenue_report(self.svc, *month_bounds(2031, 3))
        self.assertEqual(report.net_revenue_cents, 16997)
        self.assertEqual(report.net_tax_cents, 2800)
        self.assertEqual(report.cash_in_cents, 19797)
        self.assertEqual(report.products["pro"].units, 3)
        self.assertEqual(report.invoices_issued, 1)

    def test_statement_lists_invoice(self) -> None:
        invoice = issued_invoice(self.w)
        statement = customer_statement(self.svc, self.w.customer_id)
        self.assertEqual([row.invoice_id for row in statement.rows], [invoice.invoice_id])
        self.assertEqual(statement.balance_due_cents, 19797)

    def test_unknown_invoice(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.get_invoice("inv_999999")

    def test_lines_are_validated(self) -> None:
        bad = [dict(STANDARD_LINES[0], tax_code="luxury")]
        with self.assertRaises(ValidationError):
            self.svc.create_invoice(self.w.customer_id, bad)

    def test_trial_balance_is_zero(self) -> None:
        paid_invoice(self.w)
        self.assertEqual(self.svc.ledger.trial_balance(), {"USD": 0})


if __name__ == "__main__":
    unittest.main()
