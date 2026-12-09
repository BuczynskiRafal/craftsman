"""Carts.

A cart belongs to one account (``account_id``) for its whole life. Its lines keep the order in
which items were first added. Every change increments ``version``; the API uses the version for
optimistic concurrency and cache keys.

A cart carries the discount codes the customer entered (``discount_codes``, canonical upper
case, in the order they were applied). Carts saved before 1.7 have ``user_id`` instead of
``account_id`` and at most one ``coupon_code``; :meth:`Cart.from_dict` converts them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shopcart.errors import ConflictError, NotFound, ValidationError
from shopcart.validation import require_code, require_quantity, require_sku

CART_STATUSES = ("open", "checked_out", "abandoned")
MAX_CODES = 5

_DEFAULTS = {
    "lines": [],
    "discount_codes": [],
    "status": "open",
    "version": 0,
    "created_at": "",
    "updated_at": "",
}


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
    account_id: str
    lines: list[CartLine] = field(default_factory=list)
    discount_codes: list[str] = field(default_factory=list)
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

    def add_code(self, code: str, at: str) -> bool:
        """Add a discount code; False when the cart already has it."""
        self._require_open()
        code = require_code(code)
        if code in self.discount_codes:
            return False
        if len(self.discount_codes) >= MAX_CODES:
            raise ValidationError(f"a cart can carry at most {MAX_CODES} discount codes")
        self.discount_codes.append(code)
        self._touch(at)
        return True

    def remove_code(self, code: str, at: str) -> None:
        self._require_open()
        code = require_code(code)
        if code not in self.discount_codes:
            raise NotFound(f"{code} is not on cart {self.cart_id}")
        self.discount_codes.remove(code)
        self._touch(at)

    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)

    def is_empty(self) -> bool:
        return not self.lines

    def to_dict(self) -> dict:
        return {
            "cart_id": self.cart_id,
            "account_id": self.account_id,
            "lines": [line.to_dict() for line in self.lines],
            "discount_codes": list(self.discount_codes),
            "status": self.status,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Cart:
        row = {**_DEFAULTS, **data}
        if "account_id" not in row:
            row["account_id"] = row["user_id"]
        codes = row["discount_codes"]
        if row.get("coupon_code"):
            codes = [require_code(row["coupon_code"])]
        return cls(
            cart_id=row["cart_id"],
            account_id=row["account_id"],
            lines=[CartLine.from_dict(line) for line in row["lines"]],
            discount_codes=codes,
            status=row["status"],
            version=int(row["version"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
