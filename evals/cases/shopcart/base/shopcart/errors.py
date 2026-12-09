"""Exception hierarchy.

Every error a service raises on purpose is a :class:`ShopError`. The API layer turns them into
responses with ``code`` as the machine readable reason, so new errors must subclass one of these
instead of raising ``ValueError`` or ``KeyError``.
"""

from __future__ import annotations


class ShopError(Exception):
    """Base class of every expected error."""

    code = "error"


class NotFound(ShopError):
    code = "not_found"


class Forbidden(ShopError):
    code = "forbidden"


class ValidationError(ShopError):
    code = "invalid"


class ConflictError(ShopError):
    """The object changed or is in a state that does not allow the operation."""

    code = "conflict"


class CouponError(ShopError):
    """A coupon code is unknown, expired or not applicable to the cart."""

    code = "coupon"


class OutOfStock(ShopError):
    code = "out_of_stock"

    def __init__(self, sku: str, requested: int, available: int) -> None:
        super().__init__(f"{sku}: {requested} requested, {available} available")
        self.sku = sku
        self.requested = requested
        self.available = available
