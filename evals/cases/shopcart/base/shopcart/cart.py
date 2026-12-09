"""Carts.

A cart belongs to one account (``user_id``) for its whole life. Its lines keep the order in which
items were first added. Every change increments ``version``; the API uses the version for
optimistic concurrency and cache keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shopcart.errors import ConflictError, NotFound
from shopcart.validation import require_quantity, require_sku

CART_STATUSES = ("open", "checked_out", "abandoned")


@dataclass
class CartLine:
    sku: str
    quantity: int

    def to_dict(self) -> dict:
        return {"sku": self.sku, "quantity": self.quantity}

    @classmethod
    def from_dict(cls, data: dict) -> CartLine:
        return cls(sku=data["sku"], quantity=int(data["quantity"]))


@dataclass
class Cart:
    cart_id: str
    user_id: str
    lines: list[CartLine] = field(default_factory=list)
    coupon_code: str | None = None
    status: str = "open"
    version: int = 0
    created_at: str = ""
    updated_at: str = ""

    def line(self, sku: str) -> CartLine | None:
        sku = require_sku(sku)
        for line in self.lines:
            if line.sku == sku:
                return line
        return None

    def _require_open(self) -> None:
        if self.status != "open":
            raise ConflictError(f"cart {self.cart_id} is {self.status}")

    def _touch(self, at: str) -> None:
        self.version += 1
        self.updated_at = at

    def add(self, sku: str, quantity: int, at: str) -> CartLine:
        """Add ``quantity`` of ``sku``; adds to the existing line if there is one."""
        self._require_open()
        quantity = require_quantity(quantity)
        line = self.line(sku)
        if line is None:
            line = CartLine(require_sku(sku), 0)
            self.lines.append(line)
        require_quantity(line.quantity + quantity)
        line.quantity += quantity
        self._touch(at)
        return line

    def set_quantity(self, sku: str, quantity: int, at: str) -> None:
        """Set the quantity of a line; 0 removes it."""
        self._require_open()
        quantity = require_quantity(quantity, allow_zero=True)
        line = self.line(sku)
        if line is None:
            raise NotFound(f"{sku} is not in cart {self.cart_id}")
        if quantity == 0:
            self.lines.remove(line)
        else:
            line.quantity = quantity
        self._touch(at)

    def remove(self, sku: str, at: str) -> None:
        self.set_quantity(sku, 0, at)

    def set_coupon(self, code: str | None, at: str) -> None:
        self._require_open()
        self.coupon_code = code
        self._touch(at)

    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)

    def is_empty(self) -> bool:
        return not self.lines

    def to_dict(self) -> dict:
        return {
            "cart_id": self.cart_id,
            "user_id": self.user_id,
            "lines": [line.to_dict() for line in self.lines],
            "coupon_code": self.coupon_code,
            "status": self.status,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Cart:
        return cls(
            cart_id=data["cart_id"],
            user_id=data["user_id"],
            lines=[CartLine.from_dict(row) for row in data.get("lines", [])],
            coupon_code=data.get("coupon_code"),
            status=data.get("status", "open"),
            version=int(data.get("version", 0)),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )
