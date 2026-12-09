"""Sales reports, computed from the event log.

Reports read events, not the store: the log is the history of what happened, while the store
only has the current state. Cancelled orders are taken off the day and customer they were
placed on.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable

from shopcart.events import Event

UNKNOWN_CUSTOMER = "(unknown)"


def _placed_and_cancelled(events: Iterable[Event]) -> tuple[list[Event], set[str]]:
    placed, cancelled = [], set()
    for event in events:
        if event.name == "order.placed":
            placed.append(event)
        elif event.name == "order.cancelled":
            cancelled.add(event.data["order_id"])
    return placed, cancelled


def daily_revenue(events: Iterable[Event]) -> dict[str, int]:
    """Revenue in cents per UTC day (``YYYY-MM-DD``) of the orders placed that day."""
    placed, cancelled = _placed_and_cancelled(events)
    days: dict[str, int] = defaultdict(int)
    for event in placed:
        if event.data["order_id"] in cancelled:
            continue
        days[event.at[:10]] += event.data["total_cents"]
    return dict(sorted(days.items()))


def sales_by_customer(events: Iterable[Event]) -> dict[str, dict]:
    """Orders and revenue per account. Events written before 1.2 carry no account."""
    placed, cancelled = _placed_and_cancelled(events)
    result: dict[str, dict] = {}
    for event in placed:
        if event.data["order_id"] in cancelled:
            continue
        customer = event.data.get("customer", UNKNOWN_CUSTOMER)
        entry = result.setdefault(customer, {"orders": 0, "revenue_cents": 0})
        entry["orders"] += 1
        entry["revenue_cents"] += event.data["total_cents"]
    return dict(sorted(result.items()))


def top_customers(events: Iterable[Event], limit: int = 10) -> list[tuple[str, int]]:
    """Accounts with the highest revenue, highest first (ties by id)."""
    sales = sales_by_customer(events)
    ranked = sorted(sales.items(), key=lambda item: (-item[1]["revenue_cents"], item[0]))
    return [(customer, entry["revenue_cents"]) for customer, entry in ranked[:limit] if customer != UNKNOWN_CUSTOMER]


def top_products(events: Iterable[Event], limit: int = 10) -> list[tuple[str, int]]:
    """Skus by units sold, highest first (ties by sku)."""
    placed, cancelled = _placed_and_cancelled(events)
    units: Counter = Counter()
    for event in placed:
        if event.data["order_id"] in cancelled:
            continue
        units.update(event.data.get("items", {}))
    return sorted(units.items(), key=lambda item: (-item[1], item[0]))[:limit]


def cart_funnel(events: Iterable[Event]) -> dict[str, int]:
    """How many carts were created, got an item, and were checked out or abandoned."""
    created, filled, ordered, abandoned = set(), set(), set(), set()
    for event in events:
        cart_id = event.data.get("cart_id")
        if event.name == "cart.created":
            created.add(cart_id)
        elif event.name == "cart.item_added":
            filled.add(cart_id)
        elif event.name == "order.placed":
            ordered.add(cart_id)
        elif event.name == "cart.abandoned":
            abandoned.add(cart_id)
    return {
        "created": len(created),
        "with_items": len(filled & created),
        "ordered": len(ordered & created),
        "abandoned": len(abandoned & created),
    }
