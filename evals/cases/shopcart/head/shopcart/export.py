"""CSV export of orders for accounting.

``discount`` is the sum of the discount rules of an order and ``discount_rules`` their ids
(separated by ``;``); ``coupon`` and ``coupon_code`` are only filled for orders placed before
1.7.
"""

from __future__ import annotations

import csv
import io
from typing import Iterable

from shopcart.money import format_cents
from shopcart.order import Order

COLUMNS = (
    "order_id",
    "placed_at",
    "account_id",
    "status",
    "items",
    "subtotal",
    "discount",
    "discount_rules",
    "coupon",
    "coupon_code",
    "tax",
    "shipping",
    "total",
    "region",
)


def order_row(order: Order) -> dict:
    return {
        "order_id": order.order_id,
        "placed_at": order.placed_at,
        "account_id": order.account_id,
        "status": order.status,
        "items": order.item_count(),
        "subtotal": format_cents(order.subtotal_cents),
        "discount": format_cents(order.discount_cents),
        "discount_rules": ";".join(d["rule_id"] for d in order.discounts),
        "coupon": format_cents(order.coupon_cents),
        "coupon_code": order.coupon_code or "",
        "tax": format_cents(order.tax_cents),
        "shipping": format_cents(order.shipping_cents),
        "total": format_cents(order.total_cents),
        "region": order.region,
    }


def orders_csv(orders: Iterable[Order]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for order in orders:
        writer.writerow(order_row(order))
    return out.getvalue()
