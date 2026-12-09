"""Shared fixtures for the test-suite."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone

from stockroom import inventory, locations
from stockroom.clock import FixedClock
from stockroom.storage import Store

T0 = datetime(2024, 3, 6, 9, 30, tzinfo=timezone.utc)  # a Wednesday


class StoreTestCase(unittest.TestCase):
    """Creates an initialized store in a temporary directory."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="stockroom-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "stock.json")
        self.clock = FixedClock(T0)
        self.store = Store(self.path, clock=self.clock, lock_timeout=0)
        self.store.initialize()

    def other_store(self) -> Store:
        """A second handle on the same file, as another process would have."""
        return Store(self.path, clock=self.clock, lock_timeout=0)

    def seed(self) -> None:
        locations.add_location(self.store, "VAN-1", "Service van 1")
        inventory.register_item(self.store, "AB-12", "Hex bolt M6", quantity=40, unit_cost="0.12")
        inventory.register_item(self.store, "CD-34", "Washer M6", quantity=3, reorder_level=10, unit_cost="0.03")
        inventory.register_item(self.store, "EF-56", "Cable tie 200mm", location="VAN-1", quantity=0, reorder_level=0)

    def tmp_files(self) -> list[str]:
        return sorted(n for n in os.listdir(self.tmp) if n.endswith(".tmp"))
