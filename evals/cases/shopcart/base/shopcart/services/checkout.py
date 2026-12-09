"""Checkout: turn an open cart into an order.

Steps, in this order: price the cart strictly, reserve the stock, save the order, close the
cart, commit the reservation, log ``order.placed``. A failure before the commit releases the
reservation, so a failed checkout never holds stock.
"""

from __future__ import annotations

from shopcart import pricing
from shopcart.accounts import AccountDirectory
from shopcart.catalog import Catalog
from shopcart.clock import Clock, iso
from shopcart.errors import ConflictError, ValidationError
from shopcart.events import EventLog
from shopcart.inventory import Inventory
from shopcart.order import Order, OrderLine
from shopcart.promotions import CouponBook
from shopcart.storage.base import Store
from shopcart.validation import require_region


class CheckoutService:
    def __init__(
        self,
        store: Store,
        catalog: Catalog,
        inventory: Inventory,
        coupons: CouponBook,
        events: EventLog,
        clock: Clock,
        accounts: AccountDirectory,
    ) -> None:
        self.store = store
        self.catalog = catalog
        self.inventory = inventory
        self.coupons = coupons
        self.events = events
        self.clock = clock
        self.accounts = accounts

    def checkout(self, cart_id: str, region: str | None = None) -> Order:
        cart = self.store.load_cart(cart_id)
        if cart.status != "open":
            raise ConflictError(f"cart {cart_id} is {cart.status}")
        if cart.is_empty():
            raise ValidationError(f"cart {cart_id} is empty")
        account = self.accounts.get(cart.user_id)
        region = require_region(region or account.region)
        now = self.clock.now()
        quote = pricing.quote(
            cart, self.catalog, tier=account.tier, region=region, coupons=self.coupons, now=now, strict=True
        )
        self.inventory.reserve(cart.cart_id, {line.sku: line.quantity for line in quote.lines})
        try:
            order = Order(
                order_id=self.store.next_id("order"),
                user_id=cart.user_id,
                cart_id=cart.cart_id,
                lines=[
                    OrderLine(line.sku, line.name, line.quantity, line.unit_cents, line.line_cents)
                    for line in quote.lines
                ],
                subtotal_cents=quote.subtotal_cents,
                tax_cents=quote.tax_cents,
                shipping_cents=quote.shipping_cents,
                total_cents=quote.total_cents,
                coupon_code=quote.coupon_code,
                coupon_cents=quote.coupon_cents,
                region=region,
                placed_at=iso(now),
            )
            self.store.save_order(order)
            cart.status = "checked_out"
            cart.updated_at = iso(now)
            cart.version += 1
            self.store.save_cart(cart)
        except BaseException:
            self.inventory.release(cart.cart_id)
            raise
        self.inventory.commit(cart.cart_id)
        self.events.append(
            "order.placed",
            order_id=order.order_id,
            customer=order.user_id,
            cart_id=cart.cart_id,
            total_cents=order.total_cents,
            items={line.sku: line.quantity for line in order.lines},
        )
        return order
