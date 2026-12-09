"""Coupons: which coupon applies to an invoice, and how much it takes off.

A coupon takes either a percentage or a fixed amount (in cents) off the invoice subtotal. The
percentage discount is rounded once, half up, like every derived amount. Its duration says
on how many invoices it applies: ``once`` (the first invoice), ``repeating`` (the first
``duration_months`` invoices) or ``forever``. Coupons never apply to proration invoices.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from paystream import money
from paystream.errors import CatalogError, ValidationError

DURATIONS = ("once", "repeating", "forever")


@dataclass(frozen=True)
class Coupon:
    code: str
    percent_off: float | None = None
    amount_off: int | None = None
    duration: str = "once"
    duration_months: int = 0
    expires_on: dt.date | None = None
    max_redemptions: int | None = None

    def __post_init__(self) -> None:
        if (self.percent_off is None) == (self.amount_off is None):
            raise CatalogError(f"coupon {self.code}: exactly one of percent_off and amount_off")
        if self.percent_off is not None and not 0 < self.percent_off <= 100:
            raise CatalogError(f"coupon {self.code}: percent_off must be in (0, 100]")
        if self.amount_off is not None and self.amount_off <= 0:
            raise CatalogError(f"coupon {self.code}: amount_off must be positive")
        if self.duration not in DURATIONS:
            raise CatalogError(f"coupon {self.code}: unknown duration {self.duration!r}")
        if self.duration == "repeating" and self.duration_months < 1:
            raise CatalogError(f"coupon {self.code}: repeating needs duration_months >= 1")

    def describe(self) -> str:
        if self.percent_off is not None:
            off = f"{self.percent_off:g}% off"
        else:
            off = f"{money.format_money(self.amount_off or 0)} off"
        if self.duration == "once":
            return f"{off} the first invoice"
        if self.duration == "repeating":
            return f"{off} for {self.duration_months} months"
        return f"{off} forever"


def check_redeemable(coupon: Coupon, on: dt.date, redemptions: int) -> None:
    """Raise ValidationError when ``coupon`` cannot be attached to a new subscription."""
    if coupon.expires_on is not None and on > coupon.expires_on:
        raise ValidationError(f"coupon {coupon.code} expired on {coupon.expires_on}")
    if coupon.max_redemptions is not None and redemptions >= coupon.max_redemptions:
        raise ValidationError(f"coupon {coupon.code} has been fully redeemed")


def applies(coupon: Coupon, uses: int) -> bool:
    """Whether ``coupon`` still applies to an invoice after ``uses`` earlier invoices."""
    if coupon.duration == "forever":
        return True
    if coupon.duration == "once":
        return uses < 1
    return uses < coupon.duration_months


def discount_for(coupon: Coupon | None, subtotal: int) -> int:
    """The discount (cents) ``coupon`` gives on ``subtotal``; never more than the subtotal."""
    if coupon is None or subtotal <= 0:
        return 0
    if coupon.percent_off is not None:
        return min(money.percent_of(subtotal, coupon.percent_off), subtotal)
    return min(coupon.amount_off or 0, subtotal)
