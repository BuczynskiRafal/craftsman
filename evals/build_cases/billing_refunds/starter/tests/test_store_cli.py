import csv
import io
import tempfile
import unittest
from pathlib import Path

from billing import BillingService, FrozenClock, ValidationError
from billing.cli import main
from billing.exports import ledger_csv
from billing.store import Store

from tests.support import T0, issued_invoice, paid_invoice, world


class PersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "state.json"
        self.w = world()
        self.svc = self.w.svc

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_round_trip(self) -> None:
        invoice = paid_invoice(self.w)
        self.svc.save(self.path)
        loaded = BillingService.load(self.path, clock=FrozenClock(T0))
        self.assertEqual(loaded.get_invoice(invoice.invoice_id), invoice)
        self.assertEqual(loaded.store.ledger, self.svc.store.ledger)
        self.assertEqual(loaded.store.snapshot(), self.svc.store.snapshot())

    def test_ids_continue_after_load(self) -> None:
        first = issued_invoice(self.w)
        self.svc.save(self.path)
        loaded = BillingService.load(self.path, clock=FrozenClock(T0))
        second = loaded.create_invoice(self.w.customer_id, [{"product": "pro", "unit_price_cents": 1}])
        self.assertNotEqual(first.invoice_id, second.invoice_id)

    def test_idempotency_survives_load(self) -> None:
        invoice = issued_invoice(self.w)
        payment = self.svc.record_payment(invoice.invoice_id, 100, currency="USD", idempotency_key="k")
        self.svc.save(self.path)
        loaded = BillingService.load(self.path, clock=FrozenClock(T0))
        again = loaded.record_payment(invoice.invoice_id, 100, currency="USD", idempotency_key="k")
        self.assertEqual(again.payment_id, payment.payment_id)
        self.assertEqual(loaded.get_invoice(invoice.invoice_id).amount_paid_cents, 100)

    def test_no_temp_files_left(self) -> None:
        paid_invoice(self.w)
        self.svc.save(self.path)
        self.svc.save(self.path)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["state.json"])

    def test_bad_version(self) -> None:
        with self.assertRaises(ValidationError):
            Store.restore({"version": 99})


class ExportAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.w = world()
        self.invoice = paid_invoice(self.w)
        self.w.svc.save(self.dir / "state.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *argv: str) -> str:
        out = io.StringIO()
        self.assertEqual(main([*argv], out=out), 0)
        return out.getvalue()

    def test_ledger_csv_balances(self) -> None:
        rows = list(csv.DictReader(io.StringIO(ledger_csv(self.w.svc))))
        self.assertEqual(sum(int(r["debit_cents"]) for r in rows), sum(int(r["credit_cents"]) for r in rows))
        self.assertEqual({r["kind"] for r in rows}, {"issue", "payment"})

    def test_cli_report(self) -> None:
        text = self.run_cli("report", str(self.dir / "state.json"), "--month", "2031-03")
        self.assertIn("net revenue 169.97 USD", text)

    def test_cli_statement(self) -> None:
        text = self.run_cli("statement", str(self.dir / "state.json"), self.w.customer_id)
        self.assertIn(self.invoice.invoice_id, text)
        self.assertIn("balance due 0.00 USD", text)

    def test_cli_overdue_and_export(self) -> None:
        self.assertEqual(self.run_cli("overdue", str(self.dir / "state.json"), "--as-of", "2032-01-01"), "")
        self.run_cli("export-ledger", str(self.dir / "state.json"), str(self.dir / "ledger.csv"))
        self.assertTrue((self.dir / "ledger.csv").read_text(encoding="utf-8").startswith("entry_id,"))

    def test_cli_error(self) -> None:
        self.assertEqual(main(["report", str(self.dir / "missing.json"), "--month", "2031-03"], out=io.StringIO()), 1)


if __name__ == "__main__":
    unittest.main()
