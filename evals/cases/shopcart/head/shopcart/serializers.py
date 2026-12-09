"""Plain dicts for the web layer and the CLI. Amounts stay in cents; ``*_display`` fields are
formatted for people."""

from __future__ import annotations

from shopcart.accounts import Account
from shopcart.cart import Cart
from shopcart.catalog import Product
from shopcart.discounts.rules import Rule
from shopcart.money import format_cents
from shopcart.order import Order
from shopcart.pricing import Quote


def product_to_dict(product: Product, tier: str) -> dict:
    price = product.price_for(tier)
    return {
        "sku": product.sku,
        "name": product.name,
        "category": product.category,
        "price_cents": price,
        "price_display": format_cents(price),
        "active": product.active,
    }


def with_sale_price(row: dict, sale_cents: int) -> dict:
    """Add the sale price to a product row; ``sale_cents`` is None when there is no sale."""
    on_sale = sale_cents < row["price_cents"]
    row["sale_cents"] = sale_cents if on_sale else None
    row["sale_display"] = format_cents(sale_cents) if on_sale else None
    return row


def quote_to_dict(quote: Quote) -> dict:
    return {
        "lines": [
            {
                "sku": line.sku,
                "name": line.name,
                "quantity": line.quantity,
                "unit_cents": line.unit_cents,
                "line_cents": line.line_cents,
            }
            for line in quote.lines
        ],
        "subtotal_cents": quote.subtotal_cents,
        "discounts": [applied.to_dict() for applied in quote.discounts],
        "discount_cents": quote.discount_cents,
        "tax_cents": quote.tax_cents,
        "shipping_cents": quote.shipping_cents,
        "total_cents": quote.total_cents,
        "total_display": format_cents(quote.total_cents),
        "notes": list(quote.notes),
    }


def cart_to_dict(cart: Cart, quote: Quote | None = None) -> dict:
    data = {
        "cart_id": cart.cart_id,
        "account_id": cart.account_id,
        "status": cart.status,
        "version": cart.version,
        "discount_codes": list(cart.discount_codes),
        "items": [line.to_dict() for line in cart.lines],
        "item_count": cart.item_count(),
    }
    if quote is not None:
        data["quote"] = quote_to_dict(quote)
    return data


def order_to_dict(order: Order) -> dict:
    data = order.to_dict()
    data["total_display"] = format_cents(order.total_cents)
    data["reduction_cents"] = order.reduction_cents
    data["item_count"] = order.item_count()
    return data


def rule_to_dict(rule: Rule) -> dict:
    data = rule.to_dict()
    if rule.amount_cents is not None:
        data["amount_display"] = format_cents(rule.amount_cents)
    return data


def rule_to_customer_dict(rule: Rule) -> dict:
    """What a customer may see of a rule: not the other accounts it is meant for."""
    data = rule_to_dict(rule)
    data.pop("accounts", None)
    return data


def account_to_dict(account: Account) -> dict:
    data = account.to_dict()
    data.pop("wishlist")
    return data
