"""Sales tax by region.

Tax is charged on the goods after coupons, never on shipping. A region without an entry pays no
tax (the shop does not collect tax outside the listed regions).
"""

from __future__ import annotations

from decimal import Decimal

from shopcart.money import percent_of
from shopcart.validation import require_region

RATES: dict[str, Decimal] = {
    "US-CA": Decimal("7.25"),
    "US-NY": Decimal("4"),
    "US-TX": Decimal("6.25"),
    "US-WA": Decimal("6.5"),
    "US-OR": Decimal("0"),
}


def rate_for(region: str) -> Decimal:
    return RATES.get(require_region(region), Decimal("0"))


def tax_cents(taxable_cents: int, region: str) -> int:
    if taxable_cents <= 0:
        return 0
    return percent_of(taxable_cents, rate_for(region))
