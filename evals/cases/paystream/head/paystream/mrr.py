"""Monthly recurring revenue.

MRR counts active and past-due subscriptions (not trials, not suspended or cancelled ones) at
their list price: a yearly plan contributes a twelfth of its price, rounded once to the cent.
Coupons are ignored, as finance reports MRR before discounts. Amounts are cents.
"""

from __future__ import annotations

from paystream import money
from paystream.catalog import Catalog
from paystream.models import Plan, Subscription
from paystream.store import Store

COUNTED = ("active", "past_due")


def monthly_value(plan: Plan, quantity: int) -> int:
    if plan.interval == "year":
        return money.round_half_up(plan.price * quantity, 12)
    return plan.price * quantity


def subscription_mrr(catalog: Catalog, sub: Subscription) -> int:
    total = monthly_value(catalog.plan(sub.plan_code), sub.quantity)
    for code, quantity in sorted(sub.addons.items()):
        total += monthly_value(catalog.plan(code), quantity)
    return total


def mrr(store: Store, catalog: Catalog) -> int:
    return sum(
        subscription_mrr(catalog, sub) for sub in store.subscriptions.values() if sub.status in COUNTED
    )


def mrr_by_plan(store: Store, catalog: Catalog) -> dict[str, int]:
    by_plan: dict[str, int] = {}
    for sub in store.subscriptions.values():
        if sub.status in COUNTED:
            by_plan[sub.plan_code] = by_plan.get(sub.plan_code, 0) + subscription_mrr(catalog, sub)
    return dict(sorted(by_plan.items()))
