import unittest
from datetime import datetime, timezone
from decimal import Decimal

from shopcart.discounts import DiscountEngine, Rule, UsageLedger
from shopcart.errors import DiscountError, NotFound
from shopcart.pricing import QuoteLine
from tests.helpers import START, make_catalog


def line(sku, category, quantity, unit):
    return QuoteLine(sku, sku, category, quantity, unit, unit * quantity)


TEA = line("TEA-02", "pantry", 3, 550)
POT = line("POT-01", "kitchen", 1, 3400)


def percent(rule_id, pct, **kw):
    return Rule(rule_id, "percent", rule_id, percent=Decimal(pct), **kw)


class EvaluateTest(unittest.TestCase):
    def engine(self, *rules):
        self.usage = UsageLedger()
        return DiscountEngine(list(rules), self.usage)

    def test_automatic_rule_applies_without_code(self):
        engine = self.engine(percent("pantry10", "10", categories=frozenset({"pantry"})))
        result = engine.evaluate([TEA, POT], "alice", [], START)
        self.assertEqual([(d.rule_id, d.amount_cents) for d in result.discounts], [("pantry10", 165)])
        self.assertEqual(result.notes, [])

    def test_coded_rule_needs_its_code(self):
        engine = self.engine(percent("spring", "10", code="SPRING10"))
        self.assertEqual(engine.evaluate([POT], "alice", [], START).discounts, [])
        self.assertEqual(engine.evaluate([POT], "alice", ["SPRING10"], START).total_cents, 340)

    def test_order_of_kinds_regardless_of_codes(self):
        engine = self.engine(
            Rule("five", "fixed", "five", code="FIVE", amount_cents=500),
            percent("ten", "10", code="TEN"),
            Rule("tea", "bxgy", "tea", code="TEA", buy=2, get=1),
        )
        result = engine.evaluate([TEA, POT], "alice", ["FIVE", "TEN", "TEA"], START)
        self.assertEqual([d.rule_id for d in result.discounts], ["tea", "ten", "five"])
        self.assertEqual([d.amount_cents for d in result.discounts], [550, 450, 500])

    def test_priority_within_a_kind(self):
        engine = self.engine(percent("b", "50", priority=10), percent("a", "10", priority=20))
        result = engine.evaluate([POT], "alice", [], START)
        self.assertEqual([(d.rule_id, d.amount_cents) for d in result.discounts], [("b", 1700), ("a", 170)])

    def test_buy_x_get_y_counts_per_line(self):
        engine = self.engine(Rule("tea", "bxgy", "tea", buy=2, get=1, skus=frozenset({"TEA-02"})))
        seven = line("TEA-02", "pantry", 7, 550)
        self.assertEqual(engine.evaluate([seven], "alice", [], START).total_cents, 2 * 550)
        two = line("TEA-02", "pantry", 2, 550)
        self.assertEqual(engine.evaluate([two], "alice", [], START).discounts, [])

    def test_fixed_never_below_zero(self):
        engine = self.engine(Rule("big", "fixed", "big", amount_cents=10000, categories=frozenset({"pantry"})))
        result = engine.evaluate([TEA, POT], "alice", [], START)
        self.assertEqual(result.total_cents, 1650)

    def test_fixed_is_split_over_matching_lines(self):
        engine = self.engine(Rule("five", "fixed", "five", amount_cents=500))
        lines = [line("A-1", "x", 1, 1000), line("B-1", "x", 1, 3000)]
        result = engine.evaluate(lines, "alice", [], START)
        self.assertEqual(result.total_cents, 500)

    def test_min_subtotal(self):
        engine = self.engine(Rule("five", "fixed", "five", code="FIVE", amount_cents=500, min_subtotal_cents=6000))
        result = engine.evaluate([TEA, POT], "alice", ["FIVE"], START)
        self.assertEqual(result.total_cents, 0)
        self.assertEqual(result.notes, ["FIVE needs a subtotal of at least 60.00"])
        self.assertEqual(engine.evaluate([TEA, POT, POT], "alice", ["FIVE"], START).total_cents, 500)

    def test_code_that_matches_nothing_gets_a_note(self):
        engine = self.engine(percent("mugs", "10", code="MUGS10", categories=frozenset({"mugs"})))
        result = engine.evaluate([TEA], "alice", ["MUGS10"], START)
        self.assertEqual(result.notes, ["MUGS10 does not apply to the items in the cart"])

    def test_unknown_and_expired_codes(self):
        engine = self.engine(percent("old", "10", code="OLD10", ends_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        result = engine.evaluate([POT], "alice", ["OLD10", "NOSUCH"], START)
        self.assertEqual(result.discounts, [])
        self.assertEqual(result.notes, ["OLD10 is not valid now", "unknown discount code NOSUCH"])

    def test_targeted_rules(self):
        engine = self.engine(percent("vip", "20", accounts=frozenset({"bob"})))
        self.assertEqual(engine.evaluate([POT], "alice", [], START).discounts, [])
        self.assertEqual(engine.evaluate([POT], "bob", [], START).total_cents, 680)

    def test_per_account_limit(self):
        engine = self.engine(percent("welcome", "15", code="WELCOME15", per_account_limit=1))
        self.assertEqual(engine.evaluate([POT], "alice", ["WELCOME15"], START).total_cents, 510)
        self.usage.record("alice", "welcome", "ord-000001")
        result = engine.evaluate([POT], "alice", ["WELCOME15"], START)
        self.assertEqual(result.discounts, [])
        self.assertEqual(result.notes, ["WELCOME15 was already used"])
        self.assertEqual(engine.evaluate([POT], "bob", ["WELCOME15"], START).total_cents, 510)


class EngineTest(unittest.TestCase):
    def test_codes_are_unique(self):
        engine = DiscountEngine([percent("a", "5", code="SAME")], UsageLedger())
        with self.assertRaises(DiscountError):
            engine.add_rule(percent("b", "5", code="SAME"))
        engine.add_rule(percent("a", "7", code="SAME"))
        self.assertEqual(engine.rule_for_code("same").percent, Decimal("7"))

    def test_remove_rule(self):
        engine = DiscountEngine([percent("a", "5")], UsageLedger())
        engine.remove_rule("a")
        self.assertEqual(engine.rules(), [])
        with self.assertRaises(NotFound):
            engine.remove_rule("a")

    def test_check_code(self):
        engine = DiscountEngine([percent("vip", "20", code="VIP20", accounts=frozenset({"bob"}))], UsageLedger())
        self.assertEqual(engine.check_code("vip20", "bob", START).rule_id, "vip")
        with self.assertRaises(DiscountError):
            engine.check_code("VIP20", "alice", START)

    def test_sale_price(self):
        catalog = make_catalog()
        engine = DiscountEngine(
            [
                percent("pantry10", "10", categories=frozenset({"pantry"})),
                percent("coded", "50", code="HALF"),
                percent("big", "50", min_subtotal_cents=10000),
                Rule("fixed", "fixed", "fixed", amount_cents=100),
            ],
            UsageLedger(),
        )
        self.assertEqual(engine.sale_price(catalog.get("TEA-01"), 650, "alice", START), 585)
        self.assertEqual(engine.sale_price(catalog.get("POT-01"), 3400, "alice", START), 3400)


if __name__ == "__main__":
    unittest.main()
