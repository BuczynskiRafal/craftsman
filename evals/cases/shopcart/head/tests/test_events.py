import json
import tempfile
import unittest
from pathlib import Path

from shopcart.clock import FixedClock
from shopcart.events import EventLog, FileEventLog


class EventLogTest(unittest.TestCase):
    def test_append_numbers_events(self):
        log = EventLog(FixedClock())
        first = log.append("cart.created", cart_id="cart-000001", account_id="alice")
        second = log.append("order.placed", order_id="ord-000001", account_id="alice", total_cents=5)
        self.assertEqual((first.seq, second.seq), (1, 2))
        self.assertEqual(first.at, "2026-03-02T09:00:00Z")
        self.assertEqual([e.seq for e in log.named("order.placed")], [2])
        self.assertEqual(log.since(1), [second])

    def test_unknown_event(self):
        with self.assertRaises(ValueError):
            EventLog(FixedClock()).append("cart.exploded")

    def test_file_log_survives_reopen(self):
        clock = FixedClock()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            log = FileEventLog(clock, path)
            log.append("cart.created", cart_id="cart-000001", account_id="alice")
            log.append("cart.abandoned", cart_id="cart-000001", account_id="alice")
            again = FileEventLog(clock, path)
            self.assertEqual(again.all(), log.all())
            third = again.append("cart.created", cart_id="cart-000002", account_id="bob")
            self.assertEqual(third.seq, 3)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["seq"] for r in rows], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
