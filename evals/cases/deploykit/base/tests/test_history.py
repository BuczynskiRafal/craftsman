import unittest

from deploykit import history


def ev(event, at, **fields):
    record = {"event": event, "at": at}
    record.update(fields)
    return record


EVENTS = [
    ev("deploy_started", 100, release="r1"),
    ev("deploy", 130, release="r1", duration=30.0, user="ci"),
    ev("deploy_failed", 230, release="r2", duration=12.5, error="health check failed"),
    ev("rollback", 231, release="r1", previous="r2"),
    ev("deploy", 1500, release="r3", duration=900.0, user="ana"),
]


class HistoryTests(unittest.TestCase):
    def test_records(self):
        recs = history.records(EVENTS)
        self.assertEqual([r.outcome for r in recs], ["ok", "failed", "rollback", "ok"])
        self.assertEqual(recs[1].detail, "health check failed")

    def test_summarize(self):
        summary = history.summarize(history.records(EVENTS))
        self.assertEqual(summary["deploys"], 3)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["rollbacks"], 1)
        self.assertAlmostEqual(summary["mean_duration"], (30 + 12.5 + 900) / 3)
        self.assertEqual(summary["slowest"], 900.0)

    def test_slow_deploys(self):
        slow = history.slow_deploys(history.records(EVENTS))
        self.assertEqual([r.release for r in slow], ["r3"])

    def test_format(self):
        text = history.format_history(history.records(EVENTS))
        first_row = text.splitlines()[1]
        self.assertIn("r3", first_row)
        self.assertIn("15m 00s", first_row)
        self.assertIn("1 deploy(s) slower than 10m 00s", text)

    def test_empty(self):
        self.assertEqual(history.format_history([]), "no deploys yet")


if __name__ == "__main__":
    unittest.main()
