"""Coupon codes (the format before discount rules).

A coupon takes either a percentage or a fixed amount off the goods, optionally from a minimum
subtotal and until an expiry time. Coupons are still read from ``coupons.json``:

    [{"code": "SPRING10", "percent": "10", "min_subtotal": "20.00", "expires_at": "2026-06-01T00:00:00Z"}]

and turned into discount rules with :meth:`Coupon.to_rule`, so existing codes keep working.
New codes belong in ``discounts.json`` (see ``docs/discounts.md``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from shopcart.clock import parse_iso
from shopcart.discounts.rules import Rule
from shopcart.errors import CouponError, ValidationError
from shopcart.money import parse_percent, percent_of, to_cents
from shopcart.validation import require_code


@dataclass(frozen=True)
class Coupon:
    code: str
    percent: Decimal | None = None
    amount_cents: int | None = None
    min_subtotal_cents: int = 0
    expires_at: datetime | None = None
    active: bool = True

    def __post_init__(self) -> None:
        if (self.percent is None) == (self.amount_cents is None):
            raise ValidationError(f"{self.code}: give exactly one of percent and amount")

    def discount_for(self, subtotal_cents: int) -> int:
        """The amount taken off a subtotal; never more than the subtotal."""
        if self.percent is not None:
            amount = percent_of(subtotal_cents, self.percent)
        else:
            amount = self.amount_cents or 0
        return min(amount, subtotal_cents)

    def to_rule(self) -> Rule:
        """The discount rule that behaves like this coupon."""
        return Rule(
            rule_id=f"coupon-{self.code.lower()}",
            kind="percent" if self.percent is not None else "fixed",
            label=f"Coupon {self.code}",
            code=self.code,
            percent=self.percent,
            amount_cents=self.amount_cents,
            min_subtotal_cents=self.min_subtotal_cents,
            ends_at=self.expires_at,
            active=self.active,
        )

    @classmethod
    def from_dict(cls, data: dict) -> Coupon:
        return cls(
            code=require_code(data["code"]),
            percent=parse_percent(data["percent"]) if "percent" in data else None,
            amount_cents=to_cents(data["amount"]) if "amount" in data else None,
            min_subtotal_cents=to_cents(data.get("min_subtotal", "0")),
            expires_at=parse_iso(data["expires_at"]) if data.get("expires_at") else None,
            active=bool(data.get("active", True)),
        )


class CouponBook:
    def __init__(self, coupons: list[Coupon] | None = None) -> None:
        self._coupons = {c.code: c for c in coupons or []}

    def add(self, coupon: Coupon) -> None:
        self._coupons[coupon.code] = coupon

    def get(self, code: str) -> Coupon:
        coupon = self._coupons.get(require_code(code))
        if coupon is None or not coupon.active:
            raise CouponError(f"unknown coupon {code}")
        return coupon

    def all(self) -> list[Coupon]:
        return sorted(self._coupons.values(), key=lambda c: c.code)

    def check(self, code: str, subtotal_cents: int, now: datetime) -> Coupon:
        """The coupon if it can be used on a cart with this subtotal now; CouponError if not."""
        coupon = self.get(code)
        if coupon.expires_at is not None and now >= coupon.expires_at:
            raise CouponError(f"coupon {coupon.code} has expired")
        if subtotal_cents < coupon.min_subtotal_cents:
            raise CouponError(f"coupon {coupon.code} needs a subtotal of at least {coupon.min_subtotal_cents}")
        return coupon

    def to_rules(self) -> list[Rule]:
        return [coupon.to_rule() for coupon in self.all()]

    @classmethod
    def load(cls, path: Path) -> CouponBook:
        path = Path(path)
        if not path.exists():
            return cls()
        return cls([Coupon.from_dict(row) for row in json.loads(path.read_text(encoding="utf-8"))])
