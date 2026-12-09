import unittest

from metricsd.alerts.rules import AlertRule
from metricsd.alerts.state import FIRING, INACTIVE, PENDING, RESOLVED, AlertTracker
from tests.helpers import MINUTE, SECOND, T0, key

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")


class TrackerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rule = AlertRule("cpu_high", "avg(cpu[5m])", ">", 0.9, for_ms=2 * MINUTE)
        self.tracker = AlertTracker()

    def test_pending_then_firing_after_for(self) -> None:
        t = self.tracker.observe(self.rule, CPU_A, True, 0.95, T0)
        self.assertEqual((t.old, t.new), (INACTIVE, PENDING))
        self.assertIsNone(self.tracker.observe(self.rule, CPU_A, True, 0.95, T0 + MINUTE))
        t = self.tracker.observe(self.rule, CPU_A, True, 0.97, T0 + 2 * MINUTE)
        self.assertEqual((t.old, t.new, t.active_since), (PENDING, FIRING, T0))
        self.assertEqual([i.key for i in self.tracker.firing()], [CPU_A])

    def test_recovering_while_pending_goes_back_to_inactive(self) -> None:
        self.tracker.observe(self.rule, CPU_A, True, 0.95, T0)
        t = self.tracker.observe(self.rule, CPU_A, False, 0.5, T0 + MINUTE)
        self.assertEqual((t.old, t.new), (PENDING, INACTIVE))
        self.assertEqual(self.tracker.pending(), [])

    def test_resolved_after_firing(self) -> None:
        self.tracker.observe(self.rule, CPU_A, True, 0.95, T0)
        self.tracker.observe(self.rule, CPU_A, True, 0.95, T0 + 200 * SECOND)
        t = self.tracker.observe(self.rule, CPU_A, False, 0.2, T0 + 260 * SECOND)
        self.assertEqual((t.old, t.new, t.active_since), (FIRING, RESOLVED, T0))
        self.assertEqual(self.tracker.get("cpu_high", CPU_A).status, INACTIVE)

    def test_rule_without_for_fires_at_once(self) -> None:
        rule = AlertRule("down", "up", "<", 1)
        t = self.tracker.observe(rule, CPU_A, True, 0.0, T0)
        self.assertEqual(t.new, FIRING)

    def test_missing_series_resolve(self) -> None:
        rule = AlertRule("down", "up", "<", 1)
        self.tracker.observe(rule, CPU_A, True, 0.0, T0)
        self.tracker.observe(rule, CPU_B, True, 0.0, T0)
        transitions = self.tracker.resolve_missing(rule, [CPU_B], T0 + MINUTE)
        self.assertEqual([(t.key, t.new) for t in transitions], [(CPU_A, RESOLVED)])


if __name__ == "__main__":
    unittest.main()
