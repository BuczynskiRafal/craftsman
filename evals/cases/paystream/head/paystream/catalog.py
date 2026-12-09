"""The plan catalog: base plans, add-ons and coupons.

The built-in catalog is used unless the settings name a catalog file. A catalog file is JSON:

    {"plans": [{"code": "pro", "name": "Pro", "price": "29.00", "interval": "month",
                "kind": "base", "trial_days": 14, "setup_fee": "0"}],
     "coupons": [{"code": "WELCOME10", "percent_off": 10, "duration": "once"}]}

Prices are written in currency units, as strings ("29.00") or numbers (29), and kept in cents;
both forms are parsed with ``money.parse_cents`` so that a typo such as "29.999" is rejected
instead of rounded.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Iterable

from paystream import money
from paystream.coupons import Coupon
from paystream.errors import CatalogError, InvalidAmount, NotFound
from paystream.models import Plan
from paystream.periods import INTERVALS

BUILTIN_PLANS = (
    Plan("starter", "Starter", 999, "month", "base", trial_days=14),
    Plan("pro", "Pro", 2900, "month", "base", trial_days=14),
    Plan("team", "Team", 9900, "month", "base", setup_fee=4900),
    Plan("pro-annual", "Pro (annual)", 29000, "year", "base"),
    Plan("team-annual", "Team (annual)", 99000, "year", "base", setup_fee=4900),
    Plan("extra-seat", "Extra seat", 499, "month", "addon"),
    Plan("priority-support", "Priority support", 1900, "month", "addon"),
    Plan("audit-log", "Audit log retention", 750, "month", "addon"),
)

BUILTIN_COUPONS = (
    Coupon("WELCOME10", percent_off=10, duration="once"),
    Coupon("LAUNCH25", percent_off=25, duration="repeating", duration_months=3),
    Coupon("FIVEOFF", amount_off=500, duration="forever"),
)


class Catalog:
    """Plans and coupons by code."""

    def __init__(self, plans: Iterable[Plan], coupons: Iterable[Coupon] = ()) -> None:
        self.plans: dict[str, Plan] = {}
        for plan in plans:
            if plan.code in self.plans:
                raise CatalogError(f"duplicate plan code {plan.code!r}")
            self.plans[plan.code] = plan
        self.coupons: dict[str, Coupon] = {}
        for coupon in coupons:
            if coupon.code in self.coupons:
                raise CatalogError(f"duplicate coupon code {coupon.code!r}")
            self.coupons[coupon.code] = coupon

    def plan(self, code: str) -> Plan:
        try:
            return self.plans[code]
        except KeyError:
            raise NotFound(f"no plan {code!r}") from None

    def coupon(self, code: str) -> Coupon:
        try:
            return self.coupons[code.upper()]
        except KeyError:
            raise NotFound(f"no coupon {code!r}") from None

    def base_plans(self) -> list[Plan]:
        return [p for p in self.plans.values() if p.kind == "base" and p.active]

    def addons(self) -> list[Plan]:
        return [p for p in self.plans.values() if p.kind == "addon" and p.active]


def builtin() -> Catalog:
    return Catalog(BUILTIN_PLANS, BUILTIN_COUPONS)


def _price(value: Any, what: str) -> int:
    try:
        return money.parse_cents(str(value))
    except InvalidAmount as exc:
        raise CatalogError(f"{what}: {exc}") from None


def plan_from_dict(data: dict[str, Any]) -> Plan:
    code = data.get("code")
    if not isinstance(code, str) or not code:
        raise CatalogError("plan without a code")
    interval = data.get("interval", "month")
    if interval not in INTERVALS:
        raise CatalogError(f"plan {code}: unknown interval {interval!r}")
    kind = data.get("kind", "base")
    if kind not in ("base", "addon"):
        raise CatalogError(f"plan {code}: unknown kind {kind!r}")
    return Plan(
        code=code,
        name=data.get("name", code),
        price=_price(data.get("price", ""), f"plan {code} price"),
        interval=interval,
        kind=kind,
        trial_days=int(data.get("trial_days", 0)),
        setup_fee=_price(data.get("setup_fee", "0"), f"plan {code} setup_fee"),
        active=bool(data.get("active", True)),
    )


def coupon_from_dict(data: dict[str, Any]) -> Coupon:
    code = str(data.get("code", "")).upper()
    if not code:
        raise CatalogError("coupon without a code")
    amount_off = data.get("amount_off")
    expires = data.get("expires_on")
    return Coupon(
        code=code,
        percent_off=float(data["percent_off"]) if data.get("percent_off") is not None else None,
        amount_off=_price(amount_off, f"coupon {code} amount_off") if amount_off is not None else None,
        duration=data.get("duration", "once"),
        duration_months=int(data.get("duration_months", 0)),
        expires_on=dt.date.fromisoformat(expires) if expires else None,
        max_redemptions=data.get("max_redemptions"),
    )


def load(path: Path) -> Catalog:
    """Read a catalog file; raises CatalogError with the plan or coupon at fault."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"{path}: {exc}") from None
    plans = [plan_from_dict(p) for p in data.get("plans", [])]
    coupons = [coupon_from_dict(c) for c in data.get("coupons", [])]
    return Catalog(plans, coupons)
