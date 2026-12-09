import json
import tempfile
import threading
import unittest
from pathlib import Path

from shopcart.discounts.usage import UsageLedger


class UsageLedgerTest(unittest.TestCase):
    def test_count_record_release(self):
        ledger = UsageLedger()
        ledger.record("alice", "welcome", "ord-000001")
        ledger.record("alice", "spring", "ord-000001")
        ledger.record("alice", "welcome", "ord-000002")
        ledger.record("bob", "welcome", "ord-000003")
        self.assertEqual(ledger.count("alice", "welcome"), 2)
        self.assertEqual(ledger.count("bob", "spring"), 0)
        self.assertEqual(ledger.release("ord-000001"), 2)
        self.assertEqual(ledger.count("alice", "welcome"), 1)
        self.assertEqual(ledger.release("ord-000001"), 0)
        self.assertEqual([e["order_id"] for e in ledger.entries_for("alice")], ["ord-000002"])

    def test_saved_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "store" / "discount_usage.json"
            ledger = UsageLedger(path)
            ledger.record("alice", "welcome", "ord-000001")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))[0]["rule_id"], "welcome")
            self.assertEqual(UsageLedger(path).count("alice", "welcome"), 1)
            self.assertEqual([p.name for p in path.parent.iterdir() if p.suffix == ".tmp"], [])

    def test_two_ledgers_on_one_file_see_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "discount_usage.json"
            web, cli = UsageLedger(path), UsageLedger(path)
            cli.record("alice", "welcome", "ord-000001")
            web.record("bob", "welcome", "ord-000002")
            self.assertEqual(web.count("alice", "welcome"), 1)
            self.assertEqual(len(UsageLedger(path).entries_for("alice")), 1)

    def test_concurrent_records_are_all_kept(self):
        ledger = UsageLedger()

        def use(n):
            ledger.record("alice", "welcome", f"ord-{n:06d}")

        threads = [threading.Thread(target=use, args=(n,)) for n in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(ledger.count("alice", "welcome"), 30)


if __name__ == "__main__":
    unittest.main()
