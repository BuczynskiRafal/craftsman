import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from shopcart.discounts.rules import Rule, load_rules, rule_from_dict
from shopcart.errors import ValidationError
from tests.helpers import START


class RuleFromDictTest(unittest.TestCase):
    def test_percent_rule(self):
        rule = rule_from_dict(
            {
                "id": "Spring",
                "kind": "percent",
                "percent": "12.5",
                "code": "spring12",
                "categories": ["pantry"],
                "min_subtotal": "20.00",
                "per_account_limit": 2,
                "ends_at": "2026-06-01T00:00:00Z",
            }
        )
        self.assertEqual(rule.rule_id, "spring")
        self.assertEqual(rule.code, "SPRING12")
        self.assertEqual(rule.percent, Decimal("12.5"))
        self.assertEqual(rule.categories, frozenset({"pantry"}))
        self.assertEqual(rule.min_subtotal_cents, 2000)
        self.assertEqual(rule.per_account_limit, 2)
        self.assertEqual(rule.ends_at, datetime(2026, 6, 1, tzinfo=timezone.utc))
        self.assertEqual(rule.label, "spring")
        self.assertFalse(rule.is_automatic)

    def test_fixed_and_bxgy(self):
        fixed = rule_from_dict({"id": "five", "kind": "fixed", "amount": "5", "skus": ["pot-01"]})
        self.assertEqual(fixed.amount_cents, 500)
        self.assertEqual(fixed.skus, frozenset({"POT-01"}))
        self.assertIsNone(fixed.per_account_limit)
        bxgy = rule_from_dict({"id": "tea", "kind": "bxgy", "buy": 2, "get": 1, "accounts": ["Alice"]})
        self.assertEqual((bxgy.buy, bxgy.get), (2, 1))
        self.assertEqual(bxgy.accounts, frozenset({"alice"}))
        self.assertTrue(bxgy.is_automatic)

    def test_invalid_rules(self):
        bad = [
            {"kind": "percent", "percent": "5"},
            {"id": "x", "kind": "percent"},
            {"id": "x", "kind": "fixed"},
            {"id": "x", "kind": "bxgy", "buy": 2},
            {"id": "x", "kind": "magic"},
            {"id": "x", "kind": "percent", "percent": "150"},
            {"id": "x", "kind": "percent", "percent": "5", "per_account_limit": -1},
            {"id": "x", "kind": "fixed", "amount": "1", "starts_at": "2026-05-01T00:00:00Z", "ends_at": "2026-04-01T00:00:00Z"},
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                rule_from_dict(data)

    def test_round_trip_through_to_dict(self):
        rules = [
            Rule("tea", "bxgy", "Tea", buy=2, get=1, categories=frozenset({"pantry"}), per_account_limit=3),
            Rule(
                "bulk", "fixed", "Bulk", code="BULK5", amount_cents=500, min_subtotal_cents=8000,
                starts_at=START, ends_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
            ),
            Rule("vip", "percent", "VIP", percent=Decimal("12.5"), accounts=frozenset({"alice"}), active=False),
        ]
        for rule in rules:
            with self.subTest(rule=rule.rule_id):
                self.assertEqual(rule_from_dict(rule.to_dict()), rule)
        self.assertNotIn("code", rules[0].to_dict())
        self.assertEqual(rules[1].to_dict()["amount"], "5.00")


class RuleTest(unittest.TestCase):
    def test_is_live(self):
        rule = Rule(
            "x", "percent", "x", percent=Decimal("5"),
            starts_at=datetime(2026, 3, 1, tzinfo=timezone.utc), ends_at=datetime(2026, 3, 3, tzinfo=timezone.utc),
        )
        self.assertTrue(rule.is_live(START))
        self.assertFalse(rule.is_live(datetime(2026, 2, 28, tzinfo=timezone.utc)))
        self.assertFalse(rule.is_live(datetime(2026, 3, 3, tzinfo=timezone.utc)))
        self.assertFalse(Rule("y", "percent", "y", percent=Decimal("5"), active=False).is_live(START))

    def test_matches_and_accounts(self):
        rule = Rule("x", "percent", "x", percent=Decimal("5"), skus=frozenset({"TEA-01"}), accounts=frozenset({"bob"}))
        self.assertTrue(rule.matches("TEA-01", "pantry"))
        self.assertFalse(rule.matches("TEA-02", "pantry"))
        self.assertTrue(rule.allows_account("bob"))
        self.assertFalse(rule.allows_account("alice"))
        everyone = Rule("y", "percent", "y", percent=Decimal("5"))
        self.assertTrue(everyone.allows_account("alice"))
        self.assertTrue(everyone.matches("ANY-1", "misc"))


class LoadRulesTest(unittest.TestCase):
    def test_load_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "discounts.json"
            self.assertEqual(load_rules(path), [])
            path.write_text(json.dumps([{"id": "a", "kind": "percent", "percent": "5"}]), encoding="utf-8")
            self.assertEqual([r.rule_id for r in load_rules(path)], ["a"])
            path.write_text(json.dumps([{"id": "a", "kind": "percent", "percent": "5"}] * 2), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_rules(path)


if __name__ == "__main__":
    unittest.main()
