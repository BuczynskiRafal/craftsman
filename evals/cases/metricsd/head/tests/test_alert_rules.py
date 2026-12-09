import json
import unittest

from metricsd.alerts.rules import AlertRule, load_rules, parse_rule, parse_rules
from metricsd.errors import ConfigError
from tests.helpers import TempDirTestCase


class ParseRuleTests(unittest.TestCase):
    def test_full_rule(self) -> None:
        rule = parse_rule(
            {"name": "cpu_high", "expr": "avg(cpu[5m])", "op": ">=", "threshold": 0.9, "for": "10m",
             "severity": "page", "summary": "CPU"}
        )
        self.assertEqual(rule, AlertRule("cpu_high", "avg(cpu[5m])", ">=", 0.9, 600_000, "page", "CPU"))
        self.assertTrue(rule.breached(0.9))
        self.assertFalse(rule.breached(0.5))

    def test_defaults(self) -> None:
        rule = parse_rule({"name": "up", "expr": "up", "threshold": 1, "op": "<"})
        self.assertEqual((rule.for_ms, rule.severity, rule.summary), (0, "warning", ""))

    def test_errors(self) -> None:
        bad = [
            {"expr": "up", "threshold": 1},
            {"name": "x", "expr": "up", "threshold": "high"},
            {"name": "x", "expr": "up", "threshold": 1, "op": "=>"},
            {"name": "x", "expr": "up", "threshold": 1, "severity": "critical"},
            {"name": "x", "expr": "up[", "threshold": 1},
            {"name": "x", "expr": "p99(up[5m])", "threshold": 1},
            {"name": "x", "expr": "up", "threshold": 1, "for": "soon"},
            {"name": "x", "expr": "up", "threshold": 1, "extra": True},
            ["not", "an", "object"],
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ConfigError):
                parse_rule(data)


class ParseRulesTests(TempDirTestCase):
    def test_duplicate_names(self) -> None:
        rule = {"name": "x", "expr": "up", "threshold": 1}
        with self.assertRaises(ConfigError):
            parse_rules([rule, rule])

    def test_not_a_list(self) -> None:
        with self.assertRaises(ConfigError):
            parse_rules({"name": "x"})

    def test_load(self) -> None:
        path = self.write("rules.json", json.dumps([{"name": "x", "expr": "up", "threshold": 1}]))
        self.assertEqual([r.name for r in load_rules(path)], ["x"])
        self.write("bad.json", "[")
        with self.assertRaises(ConfigError):
            load_rules(self.path("bad.json"))
        with self.assertRaises(ConfigError):
            load_rules(self.path("missing.json"))


if __name__ == "__main__":
    unittest.main()
