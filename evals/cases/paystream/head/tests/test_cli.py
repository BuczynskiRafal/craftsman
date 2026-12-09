import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from paystream import cli
from paystream.clock import FixedClock
from paystream.gateway import GatewayClient, SandboxTransport
from paystream.store import Store
from tests.helpers import D


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data = self.dir / "billing.json"
        self.clock = FixedClock(D(2024, 3, 1))
        self.transport = SandboxTransport()
        self.gateway = GatewayClient(self.transport)

    def run_cli(self, *argv, expect=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(["--data", str(self.data), *argv], clock=self.clock, gateway=self.gateway, out=out)
        self.assertEqual(code, expect, err.getvalue())
        return out.getvalue() if expect == 0 else err.getvalue()

    def store(self):
        return Store.load(self.data)

    def add_customer(self, region="US-CA", card="card_ok"):
        return self.run_cli("customer", "add", "Ada", "ada@example.com", "--region", region, "--card", card).strip()

    def test_subscribe_and_show(self):
        cus = self.add_customer()
        out = self.run_cli("subscribe", cus, "team")
        self.assertIn("invoice 2024-000001 $158.73 due 2024-03-15", out)
        shown = self.run_cli("invoice", "2024-000001")
        self.assertIn("tax US-CA 7.25%", shown)
        self.assertIn("$10.73", shown)

    def test_pay_partial_and_overpay(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        out = self.run_cli("pay", "2024-000001", "100")
        self.assertIn("open, due $48.00", out)
        out = self.run_cli("pay", "2024-000001", "50.00")
        self.assertIn("paid, due $0.00", out)
        self.assertEqual(self.store().customer(cus).balance, 200)

    def test_bad_amount_is_an_error(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        err = self.run_cli("pay", "2024-000001", "12.345", expect=2)
        self.assertIn("more than two decimals", err)

    def test_charge_and_refund(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        out = self.run_cli("charge", "2024-000001")
        self.assertIn("pay_0001 $148.00 charged (ch_00001)", out)
        out = self.run_cli("refund", "pay_0001", "48", "--reason", "setup waived")
        self.assertIn("ref_0001 $48.00 refunded", out)
        self.assertEqual([path for path, _ in self.transport.requests], ["/v1/charges", "/v1/refunds"])

    def test_customer_credit(self):
        cus = self.add_customer(region="US-OR")
        self.assertIn("credit $25.00", self.run_cli("customer", "credit", cus, "25"))
        out = self.run_cli("customer", "list")
        self.assertIn("$25.00", out)

    def test_change_and_renew(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        self.clock.day = D(2024, 3, 21)
        out = self.run_cli("change", "sub_0001", "pro")
        self.assertIn("credit $27.09", out)
        self.clock.day = D(2024, 4, 1)
        out = self.run_cli("renew")
        self.assertIn("2024-000002 cus_0001 $29.00", out)
        renewal = self.store().invoice("2024-000002")
        self.assertEqual((renewal.paid, renewal.amount_due), (2709, 191))

    def test_dunning(self):
        cus = self.add_customer(region="US-OR", card="decline_card")
        self.run_cli("subscribe", cus, "team")
        self.clock.day = D(2024, 3, 16)
        out = self.run_cli("dunning")
        self.assertIn("inv_0001 retry_scheduled 2024-03-17", out)

    def test_reports(self):
        cus = self.add_customer(region="US-CA")
        self.run_cli("subscribe", cus, "team")
        self.clock.day = D(2024, 4, 20)
        aging = self.run_cli("report", "aging")
        self.assertIn("$158.73", aging.splitlines()[2])
        revenue = self.run_cli("report", "revenue")
        self.assertIn("revenue:setup", revenue)
        self.assertIn("net revenue", revenue)
        self.assertIn("$148.00", revenue.splitlines()[-1])
        self.assertIn("$99.00", self.run_cli("report", "mrr"))

    def test_export(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        target = self.dir / "out.csv"
        self.run_cli("export", "csv", "--out", str(target))
        rows = list(csv.DictReader(io.StringIO(target.read_text(encoding="utf-8"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["number"], "2024-000001")
        data = json.loads(self.run_cli("export", "json"))
        self.assertEqual(data[0]["invoice_id"], "inv_0001")

    def test_ledger_lock_refuses_backdated_payment(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        self.run_cli("ledger", "lock", "2024-03-10")
        err = self.run_cli("--today", "2024-03-05", "pay", "2024-000001", "10", expect=2)
        self.assertIn("locked", err)
        self.assertEqual(self.store().invoice("2024-000001").paid, 0)
        balances = self.run_cli("ledger", "balances", "--prefix", "revenue")
        self.assertIn("revenue:subscriptions", balances)

    def test_credit_note(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        out = self.run_cli("credit-note", "2024-000001", "49.00", "--line", "2", "--reason", "setup waived")
        self.assertIn("CN-2024-000001 $49.00 (tax $0.00)", out)
        self.assertIn("2024-000001 open, due $99.00", out)
        listed = self.run_cli("credit-notes", "--customer", cus)
        self.assertIn("setup waived", listed)
        err = self.run_cli("credit-note", "2024-000001", "1.00", "--line", "2", "--reason", "again", expect=2)
        self.assertIn("left to credit", err)

    def test_credit_note_on_paid_invoice(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        self.run_cli("pay", "2024-000001", "148")
        out = self.run_cli("credit-note", "2024-000001", "10", "--reason", "outage")
        self.assertIn("$10.00 added to the account credit of cus_0001", out)
        self.assertEqual(self.store().customer(cus).balance, 1000)

    def test_ledger_balances_show_sides(self):
        cus = self.add_customer(region="US-OR")
        self.run_cli("subscribe", cus, "team")
        out = self.run_cli("ledger", "balances")
        rows = {line.split()[0]: line.split()[1:] for line in out.splitlines()[2:]}
        self.assertEqual(rows["accounts_receivable"], ["$148.00", "Dr"])
        self.assertEqual(rows["revenue:subscriptions"], ["$99.00", "Cr"])

    def test_unknown_record(self):
        err = self.run_cli("invoice", "2024-999999", expect=2)
        self.assertIn("no invoice", err)


if __name__ == "__main__":
    unittest.main()
