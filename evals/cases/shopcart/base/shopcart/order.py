"""Orders.

An order is created from a cart at checkout and keeps the prices of that moment: later catalog
changes never change an order. Amounts are in cents; ``total_cents`` is
``subtotal_cents - coupon_cents + tax_cents + shipping_cents``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shopcart.errors import ConflictError

ORDER_STATUSES = ("placed", "paid", "shipped", "cancelled")
TRANSITIONS = {
    "placed": ("paid", "cancelled"),
    "paid": ("shipped", "cancelled"),
    "shipped": (),
    "cancelled": (),
}


@dataclass
class OrderLine:
    sku: str
    name: str
    quantity: int
    unit_cents: int
    line_cents: int

    def to_dict(self) -> dict:
        return {
            "sku": self.sku,
            "name": self.name,
            "quantity": self.quantity,
            "unit_cents": self.unit_cents,
            "line_cents": self.line_cents,
        }

    @classmethod
    def from_dict(cls, data: dict) -> OrderLine:
        return cls(
            sku=data["sku"],
            name=data.get("name", data["sku"]),
            quantity=int(data["quantity"]),
            unit_cents=int(data["unit_cents"]),
            line_cents=int(data["line_cents"]),
        )


@dataclass
class Order:
    order_id: str
    user_id: str
    cart_id: str
    lines: list[OrderLine]
    subtotal_cents: int
    tax_cents: int
    shipping_cents: int
    total_cents: int
    coupon_code: str | None = None
    coupon_cents: int = 0
    region: str = "US-CA"
    status: str = "placed"
    placed_at: str = ""
    history: list[dict] = field(default_factory=list)

    def transition(self, status: str, at: str, note: str = "") -> None:
        if status not in TRANSITIONS.get(self.status, ()):
            raise ConflictError(f"order {self.order_id}: cannot go from {self.status} to {status}")
        self.history.append({"from": self.status, "to": status, "at": at, "note": note})
        self.status = status

    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines)

    def to_dict(self) -> dict:
        return {
            "order_id": self.order_id,
            "user_id": self.user_id,
            "cart_id": self.cart_id,
            "lines": [line.to_dict() for line in self.lines],
            "subtotal_cents": self.subtotal_cents,
            "coupon_code": self.coupon_code,
            "coupon_cents": self.coupon_cents,
            "tax_cents": self.tax_cents,
            "shipping_cents": self.shipping_cents,
            "total_cents": self.total_cents,
            "region": self.region,
            "status": self.status,
            "placed_at": self.placed_at,
            "history": [dict(step) for step in self.history],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Order:
        return cls(
            order_id=data["order_id"],
            user_id=data["user_id"],
            cart_id=data["cart_id"],
            lines=[OrderLine.from_dict(row) for row in data["lines"]],
            subtotal_cents=int(data["subtotal_cents"]),
            tax_cents=int(data["tax_cents"]),
            shipping_cents=int(data["shipping_cents"]),
            total_cents=int(data["total_cents"]),
            coupon_code=data.get("coupon_code"),
            coupon_cents=int(data.get("coupon_cents", 0)),
            region=data.get("region", "US-CA"),
            status=data.get("status", "placed"),
            placed_at=data.get("placed_at", ""),
            history=[dict(step) for step in data.get("history", [])],
        )

    @property
    def goods_cents(self) -> int:
        """What the customer paid for the goods: the subtotal after the reduction, without tax
        and shipping."""
        return self.subtotal_cents - self.coupon_cents
