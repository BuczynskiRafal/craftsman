"""Discount rules.

A rule is one of three kinds:

* ``percent``: ``percent`` % off every matching line;
* ``fixed``: ``amount_cents`` off the matching lines together (never more than they cost);
* ``bxgy``: buy ``buy``, get ``get`` free, counted per matching line.

A rule with a ``code`` applies only to carts that carry the code; a rule without one applies
to every cart it matches (an *automatic* rule). ``skus`` and ``categories`` restrict the lines
a rule matches (empty: all lines), ``accounts`` restricts the accounts that may use it (empty:
everyone). Rules are loaded from ``discounts.json``; see ``docs/discounts.md``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from shopcart.clock import iso, parse_iso
from shopcart.errors import ValidationError
from shopcart.money import format_cents, parse_percent, to_cents
from shopcart.validation import require_account_id, require_code, require_count, require_sku

RULE_KINDS = ("percent", "fixed", "bxgy")


@dataclass(frozen=True)
class Rule:
    rule_id: str
    kind: str
    label: str
    code: str | None = None
    percent: Decimal | None = None
    amount_cents: int | None = None
    buy: int = 0
    get: int = 0
    skus: frozenset = frozenset()
    categories: frozenset = frozenset()
    accounts: frozenset = frozenset()
    min_subtotal_cents: int = 0
    per_account_limit: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    priority: int = 100
    active: bool = True

    def __post_init__(self) -> None:
        if self.kind not in RULE_KINDS:
            raise ValidationError(f"{self.rule_id}: unknown kind {self.kind!r}")
        if self.kind == "percent" and self.percent is None:
            raise ValidationError(f"{self.rule_id}: a percent rule needs 'percent'")
        if self.kind == "fixed" and self.amount_cents is None:
            raise ValidationError(f"{self.rule_id}: a fixed rule needs 'amount'")
        if self.kind == "bxgy" and (self.buy < 1 or self.get < 1):
            raise ValidationError(f"{self.rule_id}: a bxgy rule needs 'buy' and 'get' of at least 1")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError(f"{self.rule_id}: ends before it starts")

    @property
    def is_automatic(self) -> bool:
        return self.code is None

    def is_live(self, now: datetime) -> bool:
        if not self.active:
            return False
        if self.starts_at is not None and now < self.starts_at:
            return False
        return self.ends_at is None or now < self.ends_at

    def allows_account(self, account_id: str) -> bool:
        return not self.accounts or account_id in self.accounts

    def matches(self, sku: str, category: str) -> bool:
        if self.skus and sku not in self.skus:
            return False
        return not self.categories or category in self.categories

    def to_dict(self) -> dict:
        """The ``discounts.json`` form of the rule; ``rule_from_dict`` reads it back."""
        data: dict = {"id": self.rule_id, "kind": self.kind, "label": self.label, "priority": self.priority}
        if self.code:
            data["code"] = self.code
        if self.percent is not None:
            data["percent"] = str(self.percent)
        if self.amount_cents is not None:
            data["amount"] = format_cents(self.amount_cents)
        if self.kind == "bxgy":
            data["buy"], data["get"] = self.buy, self.get
        for name in ("skus", "categories", "accounts"):
            if getattr(self, name):
                data[name] = sorted(getattr(self, name))
        if self.min_subtotal_cents:
            data["min_subtotal"] = format_cents(self.min_subtotal_cents)
        if self.per_account_limit is not None:
            data["per_account_limit"] = self.per_account_limit
        for name in ("starts_at", "ends_at"):
            if getattr(self, name) is not None:
                data[name] = iso(getattr(self, name))
        if not self.active:
            data["active"] = False
        return data


def _time(data: dict, key: str) -> datetime | None:
    return parse_iso(data[key]) if data.get(key) else None


def rule_from_dict(data: dict) -> Rule:
    """A rule from its ``discounts.json`` form (amounts as decimal strings)."""
    try:
        rule_id = str(data["id"]).strip().lower()
        kind = data["kind"]
    except KeyError as exc:
        raise ValidationError(f"discount rule without {exc.args[0]!r}: {data!r}") from None
    if not rule_id:
        raise ValidationError("discount rule with an empty id")
    limit = data.get("per_account_limit")
    return Rule(
        rule_id=rule_id,
        kind=kind,
        label=data.get("label") or rule_id,
        code=require_code(data["code"]) if data.get("code") else None,
        percent=parse_percent(data["percent"]) if "percent" in data else None,
        amount_cents=to_cents(data["amount"]) if "amount" in data else None,
        buy=require_count(data.get("buy", 0), "buy"),
        get=require_count(data.get("get", 0), "get"),
        skus=frozenset(require_sku(s) for s in data.get("skus", [])),
        categories=frozenset(data.get("categories", [])),
        accounts=frozenset(require_account_id(a) for a in data.get("accounts", [])),
        min_subtotal_cents=to_cents(data.get("min_subtotal", "0")),
        per_account_limit=require_count(limit, "per_account_limit") if limit else None,
        starts_at=_time(data, "starts_at"),
        ends_at=_time(data, "ends_at"),
        priority=int(data.get("priority", 100)),
        active=bool(data.get("active", True)),
    )


def load_rules(path: Path) -> list[Rule]:
    path = Path(path)
    if not path.exists():
        return []
    rules = [rule_from_dict(row) for row in json.loads(path.read_text(encoding="utf-8"))]
    seen: set[str] = set()
    for rule in rules:
        if rule.rule_id in seen:
            raise ValidationError(f"duplicate discount rule id {rule.rule_id}")
        seen.add(rule.rule_id)
    return rules
