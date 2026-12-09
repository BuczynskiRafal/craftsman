import unittest
from datetime import timedelta

from billing import InvoiceStatus, NotFound, ValidationError

from tests.support import STANDARD_LINES, T0, issued_invoice, world


class InvoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_draft_has_no_ledger_entry(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, STANDARD_LINES)
        self.assertEqual(draft.status, InvoiceStatus.DRAFT)
        self.assertEqual(self.svc.ledger.entries(invoice_id=draft.invoice_id), [])

    def test_currency_comes_from_customer(self) -> None:
        eur = world("eur")
        draft = eur.svc.create_invoice(eur.customer_id, STANDARD_LINES)
        self.assertEqual(draft.currency, "EUR")

    def test_unknown_customer(self) -> None:
        with self.assertRaises(NotFound):
            self.svc.create_invoice("cus_404", STANDARD_LINES)

    def test_line_validation(self) -> None:
        for bad in (
            [],
            [{"product": "Pro Plan!", "unit_price_cents": 1}],
            [{"product": "pro", "unit_price_cents": 10.5}],
            [{"product": "pro", "unit_price_cents": -1}],
            [{"product": "pro", "unit_price_cents": 1, "quantity": 0}],
            [{"product": "pro", "unit_price_cents": 1, "colour": "red"}],
            ["pro"],
        ):
            with self.assertRaises(ValidationError, msg=repr(bad)):
                self.svc.create_invoice(self.w.customer_id, bad)

    def test_product_codes_are_normalised(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, [{"product": " PRO ", "unit_price_cents": 100}])
        self.assertEqual(draft.lines[0].product, "pro")
        self.assertEqual(draft.lines[0].tax_code, "standard")

    def test_discount_is_allocated_over_lines(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, STANDARD_LINES)
        self.svc.apply_discount(draft.invoice_id, 1000)
        discounts = [line.discount_cents for line in draft.lines]
        self.assertEqual(sum(discounts), 1000)
        self.assertEqual(discounts, [588, 118, 294])
        issued = self.svc.issue_invoice(draft.invoice_id)
        self.assertEqual(issued.net_total_cents, 15997)

    def test_discount_only_on_drafts(self) -> None:
        invoice = issued_invoice(self.w)
        with self.assertRaises(ValidationError):
            self.svc.apply_discount(invoice.invoice_id, 10)

    def test_discount_cannot_exceed_net(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, [{"product": "pro", "unit_price_cents": 100}])
        with self.assertRaises(ValidationError):
            self.svc.apply_discount(draft.invoice_id, 101)

    def test_issue_sets_dates(self) -> None:
        invoice = issued_invoice(self.w, due_days=14)
        self.assertEqual(invoice.issued_at, T0)
        self.assertEqual(invoice.due_at, T0 + timedelta(days=14))

    def test_issue_twice_rejected(self) -> None:
        invoice = issued_invoice(self.w)
        with self.assertRaises(ValidationError):
            self.svc.issue_invoice(invoice.invoice_id)

    def test_void_reverses_every_account(self) -> None:
        invoice = issued_invoice(self.w)
        self.w.clock.advance(days=1)
        self.svc.void_invoice(invoice.invoice_id, "  customer   cancelled ")
        balances = self.svc.ledger.balances(invoice_id=invoice.invoice_id)
        self.assertTrue(balances)
        self.assertEqual(set(balances.values()), {0})
        voided = self.svc.get_invoice(invoice.invoice_id)
        self.assertEqual(voided.status, InvoiceStatus.VOID)
        self.assertEqual(voided.void_reason, "customer cancelled")
        self.assertEqual(voided.balance_due_cents, 0)

    def test_void_draft_posts_nothing(self) -> None:
        draft = self.svc.create_invoice(self.w.customer_id, STANDARD_LINES)
        self.svc.void_invoice(draft.invoice_id, "typo")
        self.assertEqual(self.svc.ledger.entries(invoice_id=draft.invoice_id), [])

    def test_cannot_void_with_payment(self) -> None:
        invoice = issued_invoice(self.w)
        self.svc.record_payment(invoice.invoice_id, 100, currency="USD", idempotency_key="p1")
        with self.assertRaises(ValidationError):
            self.svc.void_invoice(invoice.invoice_id, "oops")

    def test_mutators_are_audited(self) -> None:
        invoice = issued_invoice(self.w)
        actions = [(e.action, e.subject) for e in self.svc.audit.for_subject(invoice.invoice_id)]
        self.assertEqual(actions, [("create_invoice", invoice.invoice_id), ("issue_invoice", invoice.invoice_id)])

    def test_failed_call_is_not_audited(self) -> None:
        before = len(self.svc.audit.entries())
        with self.assertRaises(NotFound):
            self.svc.issue_invoice("inv_404")
        self.assertEqual(len(self.svc.audit.entries()), before)

    def test_list_invoices(self) -> None:
        first = issued_invoice(self.w)
        draft = self.svc.create_invoice(self.w.customer_id, STANDARD_LINES)
        self.assertEqual([i.invoice_id for i in self.svc.list_invoices(self.w.customer_id)], [first.invoice_id, draft.invoice_id])
        self.assertEqual([i.invoice_id for i in self.svc.list_invoices(status="draft")], [draft.invoice_id])


if __name__ == "__main__":
    unittest.main()
