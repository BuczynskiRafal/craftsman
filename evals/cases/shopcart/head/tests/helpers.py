"""Shared fixtures for the tests."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from shopcart.accounts import Account
from shopcart.app import Shop
from shopcart.catalog import Catalog, Product
from shopcart.clock import FixedClock
from shopcart.discounts.rules import Rule
from shopcart.inventory import Inventory

START = datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)


def make_catalog() -> Catalog:
    return Catalog(
        [
            Product("MUG-RED", "Red mug", "kitchen", 1200, {"wholesale": 800}),
            Product("MUG-BLUE", "Blue mug", "kitchen", 1200, {"wholesale": 800}),
            Product("TEA-01", "Green tea", "pantry", 650),
            Product("TEA-02", "Black tea", "pantry", 550),
            Product("POT-01", "Teapot", "kitchen", 3400, {"wholesale": 2500}),
            Product("OLD-01", "Old kettle", "kitchen", 2000, active=False),
        ]
    )


def make_rules() -> list[Rule]:
    """Coded rules only, so that carts without codes keep their plain prices."""
    return [
        Rule("spring", "percent", "Spring sale", code="SPRING10", percent=Decimal("10")),
        Rule("fiveoff", "fixed", "5 off from 20", code="FIVEOFF", amount_cents=500, min_subtotal_cents=2000),
        Rule(
            "oldcode",
            "percent",
            "Winter sale",
            code="OLDCODE",
            percent=Decimal("20"),
            ends_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ),
        Rule("welcome", "percent", "Welcome", code="WELCOME15", percent=Decimal("15"), per_account_limit=1),
        Rule("tea3for2", "bxgy", "Tea: 3 for 2", code="TEA3FOR2", buy=2, get=1, categories=frozenset({"pantry"})),
    ]


def make_shop(clock: FixedClock | None = None, rules: list[Rule] | None = None) -> Shop:
    clock = clock or FixedClock(START)
    inventory = Inventory({"MUG-RED": 10, "MUG-BLUE": 10, "TEA-01": 50, "TEA-02": 50, "POT-01": 3, "OLD-01": 1})
    shop = Shop.in_memory(make_catalog(), inventory, make_rules() if rules is None else rules, clock)
    shop.accounts.add(Account("alice", "alice@example.com", "Alice"))
    shop.accounts.add(Account("bob", "bob@example.com", "Bob", tier="wholesale", region="US-NY"))
    shop.accounts.add(Account("staff", "staff@example.com", "Sam", is_staff=True))
    return shop
