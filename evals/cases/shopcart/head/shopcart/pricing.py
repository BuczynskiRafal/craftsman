"""Prices a cart.

:func:`quote` is the single place where the amounts of a cart are computed; checkout turns the
quote into an order and the API shows it. Prices come from the catalog at the moment of the
quote, for the tier of the cart's account.

Order of computation: subtotal, discounts (see ``discounts.engine``), tax (on the goods after
discounts), shipping (on the goods after discounts), total.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from shopcart import shipping, tax
from shopcart.cart import Cart
from shopcart.catalog import Catalog
from shopcart.discounts.engine import AppliedDiscount, DiscountEngine
from shopcart.errors import DiscountError, NotFound, ValidationError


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
    discounts: list[AppliedDiscount] = field(default_factory=list)
    discount_cents: int = 0
    tax_cents: int = 0
    shipping_cents: int = 0
    total_cents: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def goods_cents(self) -> int:
        return self.subtotal_cents - self.discount_cents

    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)


def price_lines(cart: Cart, catalog: Catalog, tier: str) -> list[QuoteLine]:
    """One quote line per cart line, in cart order; retired products cannot be bought."""
    lines = []
    for line in cart.lines:
        product = catalog.get(line.sku)
        if product is None:
            raise NotFound(f"no product {line.sku}")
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
    engine: DiscountEngine | None = None,
    now: datetime | None = None,
    strict: bool = False,
) -> Quote:
    """Price ``cart``.

    A discount code that cannot be used is left out with a note, or raises DiscountError when
    ``strict`` (checkout is strict, showing the cart is not).
    """
    result = Quote(lines=price_lines(cart, catalog, tier))
    result.subtotal_cents = sum(line.line_cents for line in result.lines)
    if engine is not None:
        if now is None:
            raise ValueError("quote needs 'now' to apply discounts")
        evaluation = engine.evaluate(result.lines, cart.account_id, cart.discount_codes, now)
        if strict and evaluation.notes:
            raise DiscountError(evaluation.notes[0])
        result.discounts = evaluation.discounts
        result.discount_cents = evaluation.total_cents
        result.notes.extend(evaluation.notes)
    result.tax_cents = tax.tax_cents(result.goods_cents, region)
    result.shipping_cents = shipping.shipping_cents(result.goods_cents, result.item_count(), tier)
    result.total_cents = result.goods_cents + result.tax_cents + result.shipping_cents
    return result
