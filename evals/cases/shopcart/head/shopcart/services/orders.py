"""Order lifecycle after checkout: payment, shipping, cancellation."""

from __future__ import annotations

from shopcart.clock import Clock, iso
from shopcart.discounts.usage import UsageLedger
from shopcart.events import EventLog
from shopcart.inventory import Inventory
from shopcart.order import Order
from shopcart.storage.base import Store
from shopcart.validation import require_account_id


class OrderService:
    def __init__(self, store: Store, inventory: Inventory, usage: UsageLedger, events: EventLog, clock: Clock) -> None:
        self.store = store
        self.inventory = inventory
        self.usage = usage
        self.events = events
        self.clock = clock

    def get_order(self, order_id: str) -> Order:
        return self.store.load_order(order_id)

    def list_orders(self, account_id: str) -> list[Order]:
        return self.store.list_orders(account_id=require_account_id(account_id))

    def mark_paid(self, order_id: str, reference: str) -> Order:
        order = self.store.load_order(order_id)
        order.transition("paid", iso(self.clock.now()), note=reference)
        self.store.save_order(order)
        self.events.append("order.paid", order_id=order.order_id, account_id=order.account_id, reference=reference)
        return order

    def mark_shipped(self, order_id: str, tracking: str) -> Order:
        order = self.store.load_order(order_id)
        order.transition("shipped", iso(self.clock.now()), note=tracking)
        self.store.save_order(order)
        self.events.append("order.shipped", order_id=order.order_id, account_id=order.account_id, tracking=tracking)
        return order

    def cancel(self, order_id: str, reason: str = "") -> Order:
        """Cancel a placed or paid order, put its items back in stock and give back the
        discount uses it counted."""
        order = self.store.load_order(order_id)
        order.transition("cancelled", iso(self.clock.now()), note=reason)
        self.store.save_order(order)
        self.inventory.restock({line.sku: line.quantity for line in order.lines})
        self.usage.release(order.order_id)
        self.events.append(
            "order.cancelled",
            order_id=order.order_id,
            account_id=order.account_id,
            total_cents=order.total_cents,
            reason=reason,
        )
        return order
