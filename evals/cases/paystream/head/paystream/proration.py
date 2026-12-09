"""Proration: what a subscription change in the middle of a period costs.

When a subscription changes plan or quantity on day ``on`` of its current period, the customer
gets a credit for the part of the old price they will not use and is charged for the part of the
new price they will use. Both parts cover the days from ``on`` (included) to the end of the
period (excluded): a change on the first day of the period swaps the whole price, a change on the
last day swaps one day's worth.

Amounts are cents. A prorated amount is ``price * days_left / period_days``, rounded once.
"""

from __future__ import annotations

import datetime as dt

from paystream import money, periods
from paystream.errors import ValidationError
from paystream.models import InvoiceLine, Plan
from paystream.periods import Period


def _check_inside(period: Period, on: dt.date) -> None:
    if not period.contains(on):
        raise ValidationError(f"{on} is outside the period {period.start}..{period.end}")


def days_left(period: Period, on: dt.date) -> int:
    """Days of ``period`` still to be billed for a change on ``on``, ``on`` itself included."""
    _check_inside(period, on)
    return periods.day_count(on, period.end)


def remaining_fraction(period: Period, on: dt.date) -> float:
    """Share of ``period`` that is still ahead on ``on``, for display."""
    return days_left(period, on) / period.length_days


def prorated(cents: int, period: Period, on: dt.date) -> int:
    """``cents`` for the rest of ``period`` from ``on``, rounded once."""
    return money.prorate(cents, days_left(period, on), period.length_days)


def change_lines(
    old_plan: Plan,
    old_quantity: int,
    new_plan: Plan,
    new_quantity: int,
    period: Period,
    on: dt.date,
) -> list[InvoiceLine]:
    """The credit and charge lines for changing ``old_plan`` x ``old_quantity`` to the new one.

    Returns no line for a side that is free. The credit line has a negative amount.
    """
    lines = []
    old_amount = old_plan.price * old_quantity
    new_amount = new_plan.price * new_quantity
    credit = prorated(old_amount, period, on)
    if credit:
        lines.append(
            InvoiceLine(
                description=f"Unused time on {old_plan.name} x {old_quantity}",
                amount=-credit,
                kind="proration",
                plan_code=old_plan.code,
                quantity=old_quantity,
                unit_price=old_plan.price,
                period_start=on,
                period_end=period.end,
            )
        )
    charge = prorated(new_amount, period, on)
    if charge:
        lines.append(
            InvoiceLine(
                description=f"Remaining time on {new_plan.name} x {new_quantity}",
                amount=charge,
                kind="proration",
                plan_code=new_plan.code,
                quantity=new_quantity,
                unit_price=new_plan.price,
                period_start=on,
                period_end=period.end,
            )
        )
    return lines


def net_change(lines: list[InvoiceLine]) -> int:
    """What the change costs in total, in cents (negative when the customer is owed money)."""
    return sum(line.amount for line in lines)
