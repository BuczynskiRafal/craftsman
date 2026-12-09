"""Applies discount rules to priced cart lines.

Rules stack: every usable rule applies, each one on what the rules before it left of a line.
The order is fixed: ``bxgy`` rules first, then ``percent``, then ``fixed``; within a kind by
``priority`` (lower first), then by id. So a percentage is taken off the price after free
items, and a fixed amount off the price after percentages, and no line ever goes below zero.

The engine reads lines through their ``sku``, ``category``, ``quantity``, ``unit_cents`` and
``line_cents`` attributes (``pricing.QuoteLine``); it does not know about carts or the store.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from shopcart.discounts.rules import Rule
from shopcart.discounts.usage import UsageLedger
from shopcart.errors import DiscountError, NotFound
from shopcart.money import allocate, format_cents, percent_of
from shopcart.validation import require_code

KIND_ORDER = {"bxgy": 0, "percent": 1, "fixed": 2}


@dataclass(frozen=True)
class AppliedDiscount:
    rule_id: str
    code: str | None
    label: str
    amount_cents: int

    def to_dict(self) -> dict:
        return {"rule_id": self.rule_id, "code": self.code, "label": self.label, "amount_cents": self.amount_cents}

    @classmethod
    def from_dict(cls, data: dict) -> AppliedDiscount:
        return cls(data["rule_id"], data.get("code"), data.get("label", data["rule_id"]), int(data["amount_cents"]))


@dataclass
class Evaluation:
    discounts: list[AppliedDiscount] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def total_cents(self) -> int:
        return sum(d.amount_cents for d in self.discounts)


def _order(rule: Rule) -> tuple:
    return (KIND_ORDER[rule.kind], rule.priority, rule.rule_id)


class DiscountEngine:
    def __init__(self, rules: list[Rule], usage: UsageLedger) -> None:
        self._rules: dict[str, Rule] = {}
        self.usage = usage
        for rule in rules:
            self.add_rule(rule)

    def rules(self) -> list[Rule]:
        return sorted(self._rules.values(), key=lambda r: r.rule_id)

    def add_rule(self, rule: Rule) -> None:
        """Add a rule, or replace the rule with the same id."""
        if rule.code is not None:
            for other in self._rules.values():
                if other.code == rule.code and other.rule_id != rule.rule_id:
                    raise DiscountError(f"code {rule.code} is already used by rule {other.rule_id}")
        self._rules[rule.rule_id] = rule

    def remove_rule(self, rule_id: str) -> Rule:
        try:
            return self._rules.pop(rule_id)
        except KeyError:
            raise NotFound(f"no discount rule {rule_id}") from None

    def rule_for_code(self, code: str) -> Rule:
        code = require_code(code)
        for rule in self._rules.values():
            if rule.code == code:
                return rule
        raise DiscountError(f"unknown discount code {code}")

    def why_not(self, rule: Rule, account_id: str, now: datetime) -> str | None:
        """Why the account cannot use the rule now, or None when it can."""
        name = rule.code or rule.label
        if not rule.is_live(now):
            return f"{name} is not valid now"
        if not rule.allows_account(account_id):
            return f"{name} is not available for this account"
        if rule.per_account_limit is not None and self.usage.count(account_id, rule.rule_id) >= rule.per_account_limit:
            return f"{name} was already used"
        return None

    def check_code(self, code: str, account_id: str, now: datetime) -> Rule:
        """The rule of a code the account can use now; DiscountError with the reason if not."""
        rule = self.rule_for_code(code)
        reason = self.why_not(rule, account_id, now)
        if reason is not None:
            raise DiscountError(reason)
        return rule

    def evaluate(self, lines: list, account_id: str, codes: list[str], now: datetime) -> Evaluation:
        """The discounts for priced lines of a cart of ``account_id`` carrying ``codes``.

        A code that cannot be used is left out with a note; automatic rules that do not apply
        are left out silently.
        """
        result = Evaluation()
        candidates = [r for r in self._rules.values() if r.is_automatic and self.why_not(r, account_id, now) is None]
        for code in codes:
            try:
                rule = self.check_code(code, account_id, now)
            except DiscountError as exc:
                result.notes.append(str(exc))
                continue
            if rule not in candidates:
                candidates.append(rule)

        subtotal = sum(line.line_cents for line in lines)
        remaining = [line.line_cents for line in lines]
        for rule in sorted(candidates, key=_order):
            if subtotal < rule.min_subtotal_cents:
                if rule.code:
                    result.notes.append(
                        f"{rule.code} needs a subtotal of at least {format_cents(rule.min_subtotal_cents)}"
                    )
                continue
            matching = [i for i, line in enumerate(lines) if rule.matches(line.sku, line.category)]
            amounts = self._amounts(rule, lines, remaining, matching)
            total = sum(amounts)
            if total <= 0:
                if rule.code:
                    result.notes.append(f"{rule.code} does not apply to the items in the cart")
                continue
            for index, amount in zip(matching, amounts, strict=True):
                remaining[index] -= amount
            result.discounts.append(AppliedDiscount(rule.rule_id, rule.code, rule.label, total))
        return result

    @staticmethod
    def _amounts(rule: Rule, lines: list, remaining: list[int], matching: list[int]) -> list[int]:
        """What the rule takes off each matching line, given what is left of the lines."""
        if rule.kind == "bxgy":
            amounts = []
            for index in matching:
                line = lines[index]
                free_items = line.quantity // (rule.buy + rule.get) * rule.get
                amounts.append(min(free_items * line.unit_cents, remaining[index]))
            return amounts
        if rule.kind == "percent":
            return [percent_of(remaining[index], rule.percent) for index in matching]
        pool = [remaining[index] for index in matching]
        return allocate(min(rule.amount_cents, sum(pool)), pool)

    def sale_price(self, product, unit_cents: int, account_id: str, now: datetime) -> int:
        """The unit price after the automatic percentage rules the account can use.

        Listings show it next to the regular price. Fixed and bxgy rules, and rules with a
        minimum subtotal, depend on the whole cart and are not included.
        """
        price = unit_cents
        for rule in sorted(self._rules.values(), key=_order):
            if rule.kind != "percent" or not rule.is_automatic or rule.min_subtotal_cents:
                continue
            if not rule.matches(product.sku, product.category):
                continue
            if self.why_not(rule, account_id, now) is None:
                price -= percent_of(price, rule.percent)
        return price
