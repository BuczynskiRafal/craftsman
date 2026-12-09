"""Prices a cart.

:func:`quote` is the single place where the amounts of a cart are computed; checkout turns the
quote into an order and the API shows it. Prices come from the catalog at the moment of the
quote, for the tier of the cart's account.

Order of computation: subtotal, coupon (on the subtotal), tax (on the goods after the coupon),
shipping (on the goods after the coupon), total.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from shopcart import shipping, tax
from shopcart.cart import Cart
from shopcart.catalog import Catalog
from shopcart.errors import CouponError, ValidationError
from shopcart.promotions import CouponBook


@dataclass
class QuoteLine:
    sku: str
    name: str
    category: str
    quantity: int
    unit_cents: int
    line_cents: int


@dataclass
class Quote:
    lines: list[QuoteLine] = field(default_factory=list)
    subtotal_cents: int = 0
    coupon_code: str | None = None
    coupon_cents: int = 0
    tax_cents: int = 0
    shipping_cents: int = 0
    total_cents: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def goods_cents(self) -> int:
        return self.subtotal_cents - self.coupon_cents

    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)


def price_lines(cart: Cart, catalog: Catalog, tier: str) -> list[QuoteLine]:
    """One quote line per cart line, in cart order; retired products cannot be bought."""
    lines = []
    for line in cart.lines:
        product = catalog.get(line.sku)
        if not product.active:
            raise ValidationError(f"{product.sku} is no longer sold")
        unit = product.price_for(tier)
        lines.append(
            QuoteLine(product.sku, product.name, product.category, line.quantity, unit, unit * line.quantity)
        )
    return lines


def quote(
    cart: Cart,
    catalog: Catalog,
    *,
    tier: str,
    region: str,
    coupons: CouponBook | None = None,
    now: datetime | None = None,
    strict: bool = False,
) -> Quote:
    """Price ``cart``.

    An unusable coupon is left out with a note, or raises CouponError when ``strict`` (checkout
    is strict, showing the cart is not).
    """
    result = Quote(lines=price_lines(cart, catalog, tier))
    result.subtotal_cents = sum(line.line_cents for line in result.lines)
    if cart.coupon_code and coupons is not None:
        if now is None:
            raise ValueError("quote needs 'now' to check coupons")
        try:
            coupon = coupons.check(cart.coupon_code, result.subtotal_cents, now)
        except CouponError as exc:
            if strict:
                raise
            result.notes.append(str(exc))
        else:
            result.coupon_code = coupon.code
            result.coupon_cents = coupon.discount_for(result.subtotal_cents)
    result.tax_cents = tax.tax_cents(result.goods_cents, region)
    result.shipping_cents = shipping.shipping_cents(result.goods_cents, result.item_count(), tier)
    result.total_cents = result.goods_cents + result.tax_cents + result.shipping_cents
    return result
