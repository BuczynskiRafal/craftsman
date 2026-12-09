"""Shared fixtures: a store in a temp dir, the built-in catalog, customers, a fixed clock."""

from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path

from paystream import catalog
from paystream.clock import FixedClock
from paystream.config import Settings
from paystream.gateway import GatewayClient, SandboxTransport
from paystream.models import Customer
from paystream.store import Store

D = dt.date


class Fixture:
    def __init__(self, today: dt.date = D(2024, 3, 1)) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.store = Store(self.dir / "billing.json")
        self.catalog = catalog.builtin()
        self.settings = Settings()
        self.clock = FixedClock(today)
        self.transport = SandboxTransport()
        self.gateway = GatewayClient(self.transport)

    def close(self) -> None:
        self._tmp.cleanup()

    def customer(self, region: str = "US-OR", card: str = "card_ok", balance: float = 0.0, name: str = "Ada") -> Customer:
        customer = Customer(
            id=self.store.ids.next("customer"),
            name=name,
            email=f"{name.lower()}@example.com",
            region=region,
            balance=balance,
            gateway_ref=card,
            created_on=self.clock.today(),
        )
        return self.store.add_customer(customer)


def fixture(test, today: dt.date = D(2024, 3, 1)) -> Fixture:
    fx = Fixture(today)
    test.addCleanup(fx.close)
    return fx
