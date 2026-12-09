"""Stackable discounts: rules, the engine that applies them, and per-account usage.

See ``docs/discounts.md`` for the rule format and the order in which rules are applied.
"""

from shopcart.discounts.engine import AppliedDiscount, DiscountEngine, Evaluation
from shopcart.discounts.rules import Rule, load_rules, rule_from_dict
from shopcart.discounts.usage import UsageLedger

__all__ = [
    "AppliedDiscount",
    "DiscountEngine",
    "Evaluation",
    "Rule",
    "UsageLedger",
    "load_rules",
    "rule_from_dict",
]
