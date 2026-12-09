"""Monthly recurring revenue.

MRR counts active and past-due subscriptions (not trials, not suspended or cancelled ones) at
their list price: a yearly plan contributes a twelfth of its price. Coupons are ignored, as
finance reports MRR before discounts.
"""

from __future__ import annotations

from paystream import money
from paystream.catalog import Catalog
from paystream.models import Plan, Subscription
from paystream.store import Store

COUNTED = ("active", "past_due")


def monthly_value(plan: Plan, quantity: int) -> float:
    if plan.interval == "year":
        return money.round_money(plan.price * quantity / 12)
    return money.round_money(plan.price * quantity)


def subscription_mrr(catalog: Catalog, sub: Subscription) -> float:
    total = monthly_value(catalog.plan(sub.plan_code), sub.quantity)
    for code, quantity in sorted(sub.addons.items()):
        total += monthly_value(catalog.plan(code), quantity)
    return money.round_money(total)


def mrr(store: Store, catalog: Catalog) -> float:
    return money.sum_money(
        subscription_mrr(catalog, sub) for sub in store.subscriptions.values() if sub.status in COUNTED
    )


def mrr_by_plan(store: Store, catalog: Catalog) -> dict[str, float]:
    by_plan: dict[str, float] = {}
    for sub in store.subscriptions.values():
        if sub.status in COUNTED:
            by_plan[sub.plan_code] = money.sum_money([by_plan.get(sub.plan_code, 0.0), subscription_mrr(catalog, sub)])
    return dict(sorted(by_plan.items()))
