"""Wires the parts of a shop together.

``Shop.in_memory()`` builds a shop for tests and demos; ``Shop.open(data_dir)`` one on a data
directory. Nothing else should construct services: this keeps the dependencies in one place.
"""

from __future__ import annotations

from pathlib import Path

from shopcart.accounts import AccountDirectory
from shopcart.cache import AccountCache, TTLCache
from shopcart.catalog import Catalog
from shopcart.clock import Clock, SystemClock
from shopcart.config import Config, load_config
from shopcart.discounts import DiscountEngine, Rule, UsageLedger, load_rules
from shopcart.events import EventLog, FileEventLog
from shopcart.inventory import Inventory
from shopcart.promotions import CouponBook
from shopcart.services.carts import CartService
from shopcart.services.checkout import CheckoutService
from shopcart.services.orders import OrderService
from shopcart.storage import JsonStore, MemoryStore
from shopcart.storage.base import Store


class Shop:
    def __init__(
        self,
        config: Config,
        store: Store,
        catalog: Catalog,
        inventory: Inventory,
        rules: list[Rule],
        usage: UsageLedger,
        events: EventLog,
        clock: Clock,
    ) -> None:
        self.config = config
        self.store = store
        self.catalog = catalog
        self.inventory = inventory
        self.usage = usage
        self.engine = DiscountEngine(rules, usage)
        self.events = events
        self.clock = clock
        self.accounts = AccountDirectory(store)
        self.listing_cache = TTLCache(clock, ttl_seconds=config.listing_ttl_seconds)
        self.account_cache = AccountCache(TTLCache(clock, ttl_seconds=config.history_ttl_seconds))
        self.carts = CartService(store, catalog, events, clock, self.engine)
        self.checkout = CheckoutService(
            store, catalog, inventory, self.engine, usage, events, clock, self.accounts
        )
        self.orders = OrderService(store, inventory, usage, events, clock)

    @classmethod
    def in_memory(
        cls,
        catalog: Catalog | None = None,
        inventory: Inventory | None = None,
        rules: list[Rule] | None = None,
        clock: Clock | None = None,
    ) -> Shop:
        clock = clock or SystemClock()
        return cls(
            Config(data_dir=Path(".")),
            MemoryStore(),
            catalog or Catalog(),
            inventory or Inventory(),
            list(rules or []),
            UsageLedger(),
            EventLog(clock),
            clock,
        )

    @classmethod
    def open(cls, data_dir: Path, clock: Clock | None = None) -> Shop:
        config = load_config(data_dir)
        clock = clock or SystemClock()
        catalog = Catalog.load(config.catalog_path) if config.catalog_path.exists() else Catalog()
        rules = CouponBook.load(config.coupons_path).to_rules() + load_rules(config.discounts_path)
        return cls(
            config,
            JsonStore(config.data_dir / "store"),
            catalog,
            Inventory.load(config.inventory_path),
            rules,
            UsageLedger(config.usage_path),
            FileEventLog(clock, config.events_path),
            clock,
        )

    def save_inventory(self) -> None:
        self.inventory.save(self.config.inventory_path)
