"""Loyalty points.

A customer earns ``POINTS_PER_UNIT`` points per whole currency unit paid for goods: the
subtotal after any reduction, without tax and shipping. Cancelled orders earn nothing. Points
are computed from the orders each time, never stored, so a cancellation takes its points back.
"""

from __future__ import annotations

from typing import Iterable

POINTS_PER_UNIT = 1
LEVELS = ((0, "member"), (500, "silver"), (2000, "gold"))


def points_for_order(order) -> int:
    if order.status == "cancelled":
        return 0
    paid_for_goods = order.subtotal_cents - order.coupon_cents
    return max(paid_for_goods, 0) // 100 * POINTS_PER_UNIT


def balance(orders: Iterable) -> int:
    return sum(points_for_order(order) for order in orders)


def level_for(points: int) -> str:
    name = LEVELS[0][1]
    for threshold, level in LEVELS:
        if points >= threshold:
            name = level
    return name


def points_to_next_level(points: int) -> int | None:
    """Points still needed for the next level; None at the top level."""
    for threshold, _ in LEVELS:
        if points < threshold:
            return threshold - points
    return None
