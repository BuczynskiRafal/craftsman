"""The product catalog.

Products are kept in memory and loaded from ``catalog.json``. A product that is no longer sold
is *retired* (``active`` is False) rather than removed, so that old carts and orders can still
show it; products can be removed when the catalog is reloaded from a new file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from shopcart.errors import NotFound, ValidationError
from shopcart.validation import require_sku


@dataclass
class Product:
    sku: str
    name: str
    category: str
    price_cents: int
    tier_prices: dict[str, int] = field(default_factory=dict)
    active: bool = True

    def __post_init__(self) -> None:
        self.sku = require_sku(self.sku)
        if self.price_cents < 0:
            raise ValidationError(f"{self.sku}: negative price")
        for tier, cents in self.tier_prices.items():
            if cents < 0:
                raise ValidationError(f"{self.sku}: negative {tier} price")

    def price_for(self, tier: str) -> int:
        """The unit price for an account tier; the list price when the tier has none."""
        return self.tier_prices.get(tier, self.price_cents)

    def to_dict(self) -> dict:
        return {
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "price_cents": self.price_cents,
            "tier_prices": dict(self.tier_prices),
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Product:
        return cls(
            sku=data["sku"],
            name=data["name"],
            category=data.get("category", "misc"),
            price_cents=int(data["price_cents"]),
            tier_prices={k: int(v) for k, v in data.get("tier_prices", {}).items()},
            active=bool(data.get("active", True)),
        )


class Catalog:
    def __init__(self, products: list[Product] | None = None) -> None:
        self._products: dict[str, Product] = {}
        for product in products or []:
            self.add(product)

    def add(self, product: Product) -> None:
        if product.sku in self._products:
            raise ValidationError(f"duplicate sku: {product.sku}")
        self._products[product.sku] = product

    def get(self, sku: str) -> Product | None:
        """The product with this sku, retired ones included; None when the sku is unknown.

        Discount rules name skus that may not be in the catalog (yet); a lookup that has to
        succeed raises NotFound at the call site.
        """
        return self._products.get(require_sku(sku))

    def retire(self, sku: str) -> None:
        product = self.get(sku)
        if product is None:
            raise NotFound(f"no product {sku}")
        product.active = False

    def products(self, category: str | None = None, *, include_retired: bool = False) -> list[Product]:
        """Products sorted by sku, optionally of one category."""
        found = [
            p
            for p in self._products.values()
            if (category is None or p.category == category) and (include_retired or p.active)
        ]
        return sorted(found, key=lambda p: p.sku)

    def categories(self) -> list[str]:
        return sorted({p.category for p in self._products.values() if p.active})

    def __len__(self) -> int:
        return len(self._products)

    def __contains__(self, sku: object) -> bool:
        return isinstance(sku, str) and sku.strip().upper() in self._products

    def __getitem__(self, sku: str) -> Product:
        return self.get(sku)

    @classmethod
    def load(cls, path: Path) -> Catalog:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([Product.from_dict(row) for row in rows])
