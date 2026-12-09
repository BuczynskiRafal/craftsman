import io
import tempfile
import unittest
from pathlib import Path

from billing.cli import main
from billing.clock import month_bounds
from billing.receipts import cash_basis_tax, payment_splits

from tests.support import issued_invoice, paid_invoice, world


class PaymentSplitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc
        self.invoice = issued_invoice(self.w)  # net 9999/1999/4999, tax 2300/100/400
        self.inv = self.invoice.invoice_id

    def pay(self, amount, key):
        return self.svc.record_payment(self.inv, amount, currency="USD", idempotency_key=key)

    def test_each_split_adds_up_to_its_payment(self) -> None:
        self.pay(6000, "a")
        self.pay(4500, "b")
        for split in payment_splits(self.svc, self.inv):
            self.assertEqual(sum(split.revenue.values()) + sum(split.tax.values()), split.amount_cents)
        first = payment_splits(self.svc, self.inv)[0]
        self.assertEqual(first.revenue, {"pro": 3031, "book": 606, "setup": 1515})
        self.assertEqual(first.tax, {"standard": 697, "books": 30, "reduced": 121})

    def test_settling_payment_clears_every_part(self) -> None:
        self.pay(6000, "a")
        self.pay(4500, "b")
        self.pay(self.svc.get_invoice(self.inv).balance_due_cents, "c")
        splits = payment_splits(self.svc, self.inv)
        self.assertEqual([s.amount_cents for s in splits], [6000, 4500, 9297])
        revenue: dict[str, int] = {}
        tax: dict[str, int] = {}
        for split in splits:
            for product, cents in split.revenue.items():
                revenue[product] = revenue.get(product, 0) + cents
            for code, cents in split.tax.items():
                tax[code] = tax.get(code, 0) + cents
        self.assertEqual(revenue, {"pro": 9999, "book": 1999, "setup": 4999})
        self.assertEqual(tax, {"standard": 2300, "books": 100, "reduced": 400})

    def test_no_payments(self) -> None:
        self.assertEqual(payment_splits(self.svc, self.inv), [])


class CashBasisTaxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_tax_counted_in_the_month_it_was_received(self) -> None:
        invoice = issued_invoice(self.w)
        self.svc.record_payment(invoice.invoice_id, 6000, currency="USD", idempotency_key="a")
        self.w.clock.advance(days=30)  # April 1st
        self.svc.record_payment(invoice.invoice_id, 13797, currency="USD", idempotency_key="b")
        march = cash_basis_tax(self.svc, *month_bounds(2031, 3))
        april = cash_basis_tax(self.svc, *month_bounds(2031, 4))
        self.assertEqual(march, {"books": 30, "reduced": 121, "standard": 697})
        self.assertEqual({c: march[c] + april[c] for c in march}, {"books": 100, "reduced": 400, "standard": 2300})
        self.assertEqual(cash_basis_tax(self.svc, *month_bounds(2031, 4), currency="eur"), {})

    def test_cli(self) -> None:
        paid_invoice(self.w)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.svc.save(path)
            out = io.StringIO()
            self.assertEqual(main(["cash-tax", str(path), "--month", "2031-03"], out=out), 0)
        self.assertIn("standard", out.getvalue())
        self.assertIn("23.00 USD", out.getvalue())


if __name__ == "__main__":
    unittest.main()
