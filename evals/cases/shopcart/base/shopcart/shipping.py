"""Shipping charges.

Orders whose goods (after coupons) reach ``FREE_FROM_CENTS`` ship for free; otherwise a flat
fee plus a small fee per item after the fifth. Wholesale accounts always pay the flat fee only.
"""

from __future__ import annotations

FREE_FROM_CENTS = 5000
FLAT_CENTS = 599
PER_EXTRA_ITEM_CENTS = 50
INCLUDED_ITEMS = 5


def shipping_cents(goods_cents: int, item_count: int, tier: str = "retail") -> int:
    if item_count <= 0:
        return 0
    if tier == "wholesale":
        return FLAT_CENTS
    if goods_cents >= FREE_FROM_CENTS:
        return 0
    extra = max(item_count - INCLUDED_ITEMS, 0)
    return FLAT_CENTS + extra * PER_EXTRA_ITEM_CENTS
