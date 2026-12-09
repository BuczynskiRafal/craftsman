"""Wishlist rows for display.

An account keeps a list of skus it wants. Products in it can be retired or disappear from the
catalog later; such entries are shown as unavailable instead of failing the whole list.
"""

from __future__ import annotations

from shopcart.catalog import Catalog
from shopcart.errors import NotFound
from shopcart.money import format_cents


def wishlist_view(catalog: Catalog, skus: list[str], tier: str = "retail") -> list[dict]:
    rows = []
    for sku in skus:
        try:
            product = catalog.get(sku)
        except NotFound:
            rows.append({"sku": sku, "name": None, "available": False, "price_display": None})
            continue
        rows.append(
            {
                "sku": product.sku,
                "name": product.name,
                "available": product.active,
                "price_display": format_cents(product.price_for(tier)) if product.active else None,
            }
        )
    return rows


def missing_skus(catalog: Catalog, skus: list[str]) -> list[str]:
    """Wishlist skus that are not sold any more (retired)."""
    return [row["sku"] for row in wishlist_view(catalog, skus) if not row["available"]]
