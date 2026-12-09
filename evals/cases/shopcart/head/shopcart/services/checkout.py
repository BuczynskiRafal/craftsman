"""Checkout: turn an open cart into an order.

Steps, in this order: price the cart strictly, reserve the stock, save the order, close the
cart, commit the reservation, count the discount uses, log ``order.placed``. A failure before
the commit releases the reservation, so a failed checkout never holds stock.
"""

from __future__ import annotations

import threading

from shopcart import pricing
from shopcart.accounts import AccountDirectory
from shopcart.cart import Cart
from shopcart.catalog import Catalog
from shopcart.clock import Clock, iso
from shopcart.discounts.engine import DiscountEngine
from shopcart.discounts.usage import UsageLedger
from shopcart.errors import ConflictError, ValidationError
from shopcart.events import EventLog
from shopcart.inventory import Inventory
from shopcart.order import Order, OrderLine
from shopcart.storage.base import Store
from shopcart.validation import require_region


class CheckoutService:
    def __init__(
        self,
        store: Store,
        catalog: Catalog,
        inventory: Inventory,
        engine: DiscountEngine,
        usage: UsageLedger,
        events: EventLog,
        clock: Clock,
        accounts: AccountDirectory,
    ) -> None:
        self.store = store
        self.catalog = catalog
        self.inventory = inventory
        self.engine = engine
        self.usage = usage
        self.events = events
        self.clock = clock
        self.accounts = accounts
        self._lock = threading.Lock()

    def checkout(self, cart_id: str, region: str | None = None) -> Order:
        # One checkout at a time: the per-account limits are checked when the cart is priced
        # and the uses are counted after the order is saved.
        with self._lock:
            return self._checkout(cart_id, region)

    def _checkout(self, cart_id: str, region: str | None) -> Order:
        cart = self.store.load_cart(cart_id)
        if cart.status != "open":
            raise ConflictError(f"cart {cart_id} is {cart.status}")
        if cart.is_empty():
            raise ValidationError(f"cart {cart_id} is empty")
        account = self.accounts.get(cart.account_id)
        region = require_region(region or account.region)
        now = self.clock.now()
        quote = pricing.quote(
            cart, self.catalog, tier=account.tier, region=region, engine=self.engine, now=now, strict=True
        )
        self.inventory.reserve(cart.cart_id, {line.sku: line.quantity for line in quote.lines})
        try:
            order = Order(
                order_id=self.store.next_id("order"),
                account_id=cart.account_id,
                cart_id=cart.cart_id,
                lines=[
                    OrderLine(line.sku, line.name, line.quantity, line.unit_cents, line.line_cents)
                    for line in quote.lines
                ],
                subtotal_cents=quote.subtotal_cents,
                tax_cents=quote.tax_cents,
                shipping_cents=quote.shipping_cents,
                total_cents=quote.total_cents,
                discounts=[applied.to_dict() for applied in quote.discounts],
                discount_cents=quote.discount_cents,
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
        self._count_uses(cart, quote)
        self.events.append(
            "order.placed",
            order_id=order.order_id,
            account_id=order.account_id,
            cart_id=cart.cart_id,
            total_cents=order.total_cents,
            discount_cents=order.discount_cents,
            items={line.sku: line.quantity for line in order.lines},
        )
        return order

    def _count_uses(self, cart: Cart, quote: pricing.Quote) -> None:
        """One use per discount rule of the quote, for the per-account limits. A cart is checked
        out once, so the cart id is the reference of its uses."""
        for applied in quote.discounts:
            self.usage.record(cart.account_id, applied.rule_id, cart.cart_id)
