import unittest

from billing import InvariantViolation, Posting
from billing.ledger import merge_postings, reversal, valid_account

from tests.support import T0, issued_invoice, paid_invoice, world


class LedgerInvariantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.ledger = self.w.svc.ledger

    def test_unbalanced_entry_rejected(self) -> None:
        with self.assertRaises(InvariantViolation):
            self.ledger.post("manual", at=T0, currency="USD", postings=[Posting("cash", debit_cents=10), Posting("receivable", credit_cents=9)])
        self.assertEqual(self.w.svc.store.ledger, [])

    def test_unknown_account_rejected(self) -> None:
        with self.assertRaises(InvariantViolation):
            self.ledger.post("manual", at=T0, currency="USD", postings=[Posting("cash", debit_cents=10), Posting("refunds", credit_cents=10)])
        for account in ("cash", "receivable", "revenue:pro", "tax_payable:standard"):
            self.assertTrue(valid_account(account))
        for account in ("revenue:", "tax_payable", "expenses", "refunds:pro"):
            self.assertFalse(valid_account(account))

    def test_negative_amount_rejected(self) -> None:
        with self.assertRaises(InvariantViolation):
            self.ledger.post("manual", at=T0, currency="USD", postings=[Posting("cash", debit_cents=-10), Posting("receivable", debit_cents=10)])

    def test_merge_postings_combines_and_drops_zero(self) -> None:
        merged = merge_postings([
            Posting("revenue:pro", credit_cents=5),
            Posting("tax_payable:zero", credit_cents=0),
            Posting("revenue:pro", credit_cents=7),
            Posting("receivable", debit_cents=12),
        ])
        self.assertEqual(merged, (Posting("revenue:pro", credit_cents=12), Posting("receivable", debit_cents=12)))

    def test_reversal_swaps_sides(self) -> None:
        self.assertEqual(reversal([Posting("cash", debit_cents=3)]), [Posting("cash", credit_cents=3)])

    def test_issue_entry_postings(self) -> None:
        invoice = issued_invoice(self.w)
        (entry,) = self.ledger.entries(invoice_id=invoice.invoice_id)
        self.assertEqual(entry.kind, "issue")
        self.assertEqual(entry.debit_total, entry.credit_total)
        balances = self.ledger.balances(invoice_id=invoice.invoice_id)
        self.assertEqual(balances["receivable"], 19797)
        self.assertEqual(balances["revenue:pro"], -9999)
        self.assertEqual(balances["revenue:book"], -1999)
        self.assertEqual(balances["revenue:setup"], -4999)
        self.assertEqual(balances["tax_payable:standard"], -2300)
        self.assertEqual(balances["tax_payable:books"], -100)
        self.assertEqual(balances["tax_payable:reduced"], -400)

    def test_entries_filter_by_period(self) -> None:
        paid_invoice(self.w)
        self.w.clock.advance(days=40)
        later = issued_invoice(self.w)
        self.assertEqual(len(self.ledger.entries(end=T0.replace(day=31))), 2)
        self.assertEqual([e.invoice_id for e in self.ledger.entries(start=self.w.clock.now())], [later.invoice_id])

    def test_trial_balance_per_currency(self) -> None:
        paid_invoice(self.w)
        eur = world("EUR")
        paid_invoice(eur)
        self.assertEqual(self.ledger.trial_balance(), {"USD": 0})
        self.assertEqual(eur.svc.ledger.trial_balance(), {"EUR": 0})


if __name__ == "__main__":
    unittest.main()
