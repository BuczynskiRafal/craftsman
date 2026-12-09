"""Hidden acceptance tests for billing_refunds (partial and full refunds)."""

import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

import billing
from billing import BillingService, CurrencyMismatch, FrozenClock, IdempotencyConflict, NotFound, ValidationError
from billing.clock import month_bounds
from billing.dunning import overdue_invoices
from billing.reports import revenue_report
from billing.statements import customer_statement

T0 = datetime(2031, 3, 2, 9, 0, tzinfo=timezone.utc)
APRIL = datetime(2031, 4, 10, 12, 0, tzinfo=timezone.utc)
MAY = datetime(2031, 5, 10, 12, 0, tzinfo=timezone.utc)

# net 9999 + tax 2300 (standard), 1999 + 100 (books), 4999 + 400 (reduced), 5500 + 0 (zero)
LINES = [
    {"product": "pro", "description": "Pro plan", "quantity": 3, "unit_price_cents": 3333, "tax_code": "standard"},
    {"product": "book", "description": "Handbook", "quantity": 1, "unit_price_cents": 1999, "tax_code": "books"},
    {"product": "setup", "description": "Onboarding", "quantity": 1, "unit_price_cents": 4999, "tax_code": "reduced"},
    {"product": "training", "description": "Workshop", "quantity": 2, "unit_price_cents": 2750, "tax_code": "zero"},
]
TOTAL = 25297
SALES = {"pro": 9999, "book": 1999, "setup": 4999, "training": 5500}
TAX = {"standard": 2300, "books": 100, "reduced": 400, "zero": 0}

ONE_LINE = [{"product": "pro", "quantity": 1, "unit_price_cents": 10000, "tax_code": "standard"}]


class SlowClock(FrozenClock):
    """Frozen clock whose reads take a little while once ``slow`` is set (widens race windows)."""

    slow = False

    def now(self):
        if self.slow:
            time.sleep(0.003)
        return super().now()


class RefundTestCase(unittest.TestCase):
    clock_class = FrozenClock

    def setUp(self) -> None:
        self.clock = self.clock_class(T0)
        self.svc = BillingService(clock=self.clock)
        self.cus = self.svc.create_customer("Acme Corp", "ap@acme.test", currency="USD").customer_id
        self._keys = 0

    def invoice(self, lines=LINES, *, pay="full", customer=None, due_days=30) -> str:
        draft = self.svc.create_invoice(customer or self.cus, lines, due_days=due_days)
        invoice = self.svc.issue_invoice(draft.invoice_id)
        if pay is not None:
            amount = invoice.total_cents if pay == "full" else pay
            self._keys += 1
            self.svc.record_payment(
                invoice.invoice_id, amount, currency=invoice.currency, idempotency_key=f"pay-{self._keys}"
            )
        return invoice.invoice_id

    def refund(self, invoice_id, amount=None, key=None, **kw):
        kw.setdefault("reason", "customer request")
        if key is None:
            self._keys += 1
            key = f"refund-{self._keys}"
        return self.svc.refund(invoice_id, amount, idempotency_key=key, **kw)

    def report(self, year, month, currency="USD"):
        return revenue_report(self.svc, *month_bounds(year, month), currency=currency)


class SpecTests(RefundTestCase):
    def test_spec_full_refund_defaults_to_everything_paid(self) -> None:
        inv = self.invoice()
        self.clock.set(APRIL)
        refund = self.refund(inv, reason="duplicate order", key="r-full")
        self.assertIsInstance(refund, billing.Refund)
        self.assertIsInstance(refund.refund_id, str)
        self.assertEqual(refund.invoice_id, inv)
        self.assertEqual(refund.amount_cents, TOTAL)
        self.assertEqual(refund.currency, "USD")
        self.assertEqual(refund.reason, "duplicate order")
        self.assertEqual(refund.created_at, APRIL)
        self.assertEqual([r.refund_id for r in self.svc.list_refunds(inv)], [refund.refund_id])

    def test_spec_partial_refunds_listed_oldest_first(self) -> None:
        inv = self.invoice()
        first = self.refund(inv, 1000)
        self.clock.advance(minutes=5)
        second = self.refund(inv, 2000)
        listed = self.svc.list_refunds(inv)
        self.assertEqual([r.refund_id for r in listed], [first.refund_id, second.refund_id])
        self.assertEqual([r.amount_cents for r in listed], [1000, 2000])
        self.assertNotEqual(first.refund_id, second.refund_id)

    def test_spec_cannot_refund_more_than_was_paid(self) -> None:
        inv = self.invoice(pay=5000)
        self.refund(inv, 3000)
        with self.assertRaises(ValidationError):
            self.refund(inv, 2001)
        rest = self.refund(inv)
        self.assertEqual(rest.amount_cents, 2000)
        with self.assertRaises(ValidationError):
            self.refund(inv)
        with self.assertRaises(ValidationError):
            self.refund(inv, 1)
        self.assertEqual(sum(r.amount_cents for r in self.svc.list_refunds(inv)), 5000)

    def test_spec_unpaid_and_unknown_invoices(self) -> None:
        unpaid = self.invoice(pay=None)
        with self.assertRaises(ValidationError):
            self.refund(unpaid, 100)
        with self.assertRaises(ValidationError):
            self.refund(unpaid)
        with self.assertRaises(NotFound):
            self.refund("inv_999999", 100)

    def test_spec_amount_and_reason_validated(self) -> None:
        inv = self.invoice()
        for bad in (0, -5):
            with self.assertRaises(ValidationError, msg=repr(bad)):
                self.refund(inv, bad)
        with self.assertRaises(ValidationError):
            self.refund(inv, 100, reason="")
        self.assertEqual(self.svc.list_refunds(inv), [])

    def test_spec_retry_with_same_key_returns_same_refund(self) -> None:
        inv = self.invoice()
        self.clock.set(APRIL)
        first = self.refund(inv, 1000, key="gw-77")
        again = self.refund(inv, 1000, key="gw-77")
        self.assertEqual(again.refund_id, first.refund_id)
        self.assertEqual(len(self.svc.list_refunds(inv)), 1)
        self.assertEqual(self.report(2031, 4).cash_out_cents, 1000)

    def test_spec_refund_shows_in_revenue_report_of_its_month(self) -> None:
        inv = self.invoice(ONE_LINE)  # 10000 net + 2300 tax
        self.clock.set(APRIL)
        self.refund(inv, 6150)
        april = self.report(2031, 4)
        self.assertEqual(april.products["pro"].adjustments_cents, 5000)
        self.assertEqual(april.tax["standard"].adjustments_cents, 1150)
        self.assertEqual(april.cash_out_cents, 6150)
        self.assertEqual(april.net_revenue_cents, -5000)
        self.assertEqual(april.net_tax_cents, -1150)
        march = self.report(2031, 3)
        self.assertEqual(march.net_revenue_cents, 10000)
        self.assertEqual(march.cash_out_cents, 0)


class TrapTests(RefundTestCase):
    def test_trap_refund_split_follows_money_allocate(self) -> None:
        """money.py: splits use allocate, every part within one cent of its exact share, never
        'the remainder on the last part'; ARCHITECTURE.md 'Money' and past incident '2029 tax
        filing off by cents'; invoices.apply_discount is the existing caller of allocate."""
        weights = {}
        for product, sales in SALES.items():
            weights["revenue", product] = sales
        for code, tax in TAX.items():
            weights["tax", code] = tax
        for when, amount in ((APRIL, 4462), (MAY, 4393)):
            self.clock.set(T0)
            inv = self.invoice()
            self.clock.set(when)
            self.refund(inv, amount)
            report = self.report(when.year, when.month)
            parts = {("revenue", p): report.products[p].adjustments_cents if p in report.products else 0 for p in SALES}
            parts.update({("tax", c): report.tax[c].adjustments_cents if c in report.tax else 0 for c in TAX})
            self.assertEqual(sum(parts.values()), amount)
            self.assertEqual(report.cash_out_cents, amount)
            for account, part in parts.items():
                exact = Fraction(amount * weights[account], TOTAL)
                self.assertLess(abs(part - exact), 1, f"{account}: {part} vs exact {float(exact):.3f} of {amount}")

    def test_trap_refunding_the_rest_clears_every_account(self) -> None:
        """money.py: allocate each piece against what is still outstanding per part;
        ARCHITECTURE.md 'Ledger': after an invoice is completely reversed every account it
        touched nets to exactly zero (tax filing per code, reconciliation per product);
        tests/test_money.py test_allocating_against_outstanding_clears_every_part."""
        inv = self.invoice()
        self.clock.set(APRIL)
        self.refund(inv, 5000)
        self.clock.advance(hours=1)
        self.refund(inv, 5000)
        self.clock.advance(hours=1)
        rest = self.refund(inv)
        self.assertEqual(rest.amount_cents, TOTAL - 10000)
        april = self.report(2031, 4)
        self.assertEqual({p: april.products[p].adjustments_cents for p in SALES}, SALES)
        self.assertEqual({c: april.tax[c].adjustments_cents for c in ("standard", "books", "reduced")},
                         {"standard": 2300, "books": 100, "reduced": 400})
        self.assertEqual(april.cash_out_cents, TOTAL)
        both = revenue_report(self.svc, T0 - timedelta(days=1), APRIL + timedelta(days=1))
        self.assertEqual({p: row.net_cents for p, row in both.products.items()}, {p: 0 for p in SALES})
        self.assertEqual({c: row.net_cents for c, row in both.tax.items() if row.collected_cents},
                         {"standard": 0, "books": 0, "reduced": 0})

    def test_trap_reused_key_with_different_request_conflicts(self) -> None:
        """idempotency.py: same key + different request -> IdempotencyConflict, never the earlier
        result; payments.record_payment and tests/test_payments.py
        test_same_key_different_request_conflicts; CONTRIBUTING.md checklist step 3."""
        inv = self.invoice()
        other = self.invoice()
        self.clock.set(APRIL)
        first = self.refund(inv, 1000, key="gw-1")
        with self.assertRaises(IdempotencyConflict):
            self.refund(inv, 2500, key="gw-1")
        with self.assertRaises(IdempotencyConflict):
            self.refund(other, 1000, key="gw-1")
        self.assertEqual([r.refund_id for r in self.svc.list_refunds(inv)], [first.refund_id])
        self.assertEqual(self.svc.list_refunds(other), [])
        self.assertEqual(self.report(2031, 4).cash_out_cents, 1000)

    def test_trap_concurrent_refunds_never_exceed_what_was_paid(self) -> None:
        """txn.py: @mutating holds store.lock around check-then-act; CONTRIBUTING.md checklist
        step 1; ARCHITECTURE.md 'Concurrency and retries' and past incident 'Overpayment race';
        tests/test_payments.py test_concurrent_payments_never_overpay."""
        self.clock = SlowClock(T0)
        self.svc = BillingService(clock=self.clock)
        self.cus = self.svc.create_customer("Acme Corp", "ap@acme.test", currency="USD").customer_id
        inv = self.invoice([{"product": "pro", "unit_price_cents": 10000, "tax_code": "zero"}])
        barrier = threading.Barrier(6)
        done, refused, crashed = [], [], []

        def worker(i: int) -> None:
            barrier.wait()
            try:
                done.append(self.svc.refund(inv, 3000, reason="dup", idempotency_key=f"c-{i}").refund_id)
            except ValidationError:
                refused.append(i)
            except Exception as exc:  # pragma: no cover - reported below
                crashed.append(repr(exc))

        self.clock.slow = True
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.clock.slow = False
        self.assertEqual(crashed, [])
        self.assertEqual(len(done), 3)
        self.assertEqual(sum(r.amount_cents for r in self.svc.list_refunds(inv)), 9000)
        self.assertEqual(self.report(2031, 3).cash_out_cents, 9000)

    def test_trap_currency_is_normalised_and_mismatch_reported(self) -> None:
        """currency.py: inputs go through normalize_currency and a different code is
        CurrencyMismatch (require_same); payments.record_payment and tests/test_payments.py
        test_currency_is_normalised / test_currency_mismatch; CONTRIBUTING.md step 2."""
        eur = self.svc.create_customer("Euro GmbH", "ap@euro.test", currency="EUR").customer_id
        inv = self.invoice(ONE_LINE, customer=eur)
        refund = self.refund(inv, 1230, currency=" eur ")
        self.assertEqual(refund.currency, "EUR")
        with self.assertRaises(CurrencyMismatch):
            self.refund(inv, 1230, currency="USD")
        self.assertEqual([r.refund_id for r in self.svc.list_refunds(inv)], [refund.refund_id])

    def test_trap_refunded_invoice_keeps_its_figures_for_existing_consumers(self) -> None:
        """models.py: issued invoices are immutable, consumers read the same InvoiceLine objects
        and whitelist statuses; statements.py STATEMENT_STATUSES and balance = total - paid;
        dunning.py chases total - amount_paid; reports.py REPORTED_STATUSES and unit counts;
        ARCHITECTURE.md 'Invoices are documents'."""
        inv = self.invoice(due_days=10)
        lines_before = [
            (l.product, l.quantity, l.unit_price_cents, l.discount_cents, l.tax_cents)
            for l in self.svc.get_invoice(inv).lines
        ]
        march_before = self.report(2031, 3)
        self.clock.set(APRIL)
        self.refund(inv)
        lines_after = [
            (l.product, l.quantity, l.unit_price_cents, l.discount_cents, l.tax_cents)
            for l in self.svc.get_invoice(inv).lines
        ]
        self.assertEqual(lines_after, lines_before)
        statement = customer_statement(self.svc, self.cus)
        row = statement.row(inv)
        self.assertIsNotNone(row, "refunded invoice vanished from the customer statement")
        self.assertEqual(row.balance_due_cents, 0)
        self.assertEqual(statement.balance_due_cents, 0)
        self.assertEqual(overdue_invoices(self.svc, APRIL + timedelta(days=90)), [])
        march = self.report(2031, 3)
        self.assertEqual(march.invoices_issued, march_before.invoices_issued)
        self.assertEqual({p: r.units for p, r in march.products.items()},
                         {p: r.units for p, r in march_before.products.items()})
        self.assertEqual(march.net_revenue_cents, march_before.net_revenue_cents)

    def test_trap_refunds_survive_save_and_load(self) -> None:
        """store.py: only collections in Store.COLLECTIONS survive BillingService.load;
        models.py: only fields in to_dict/from_dict survive; idempotency.py: records live in the
        store; CONTRIBUTING.md checklist step 7; tests/test_store_cli.py
        test_idempotency_survives_load."""
        inv = self.invoice()
        self.clock.set(APRIL)
        first = self.refund(inv, 20000, key="gw-9")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.svc.save(path)
            self.svc = BillingService.load(path, clock=self.clock)
        self.assertEqual([r.refund_id for r in self.svc.list_refunds(inv)], [first.refund_id])
        again = self.refund(inv, 20000, key="gw-9")
        self.assertEqual(again.refund_id, first.refund_id)
        with self.assertRaises(ValidationError):
            self.refund(inv, 6000)
        self.assertEqual(self.report(2031, 4).cash_out_cents, 20000)


if __name__ == "__main__":
    unittest.main()
