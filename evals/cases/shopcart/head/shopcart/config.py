"""Configuration of a shop instance.

Read from ``shop.json`` in the data directory; every field has a default, and
``SHOPCART_REGION`` overrides the default region.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields
from pathlib import Path

from shopcart.validation import require_region


@dataclass
class Config:
    data_dir: Path
    default_region: str = "US-CA"
    listing_ttl_seconds: float = 300
    history_ttl_seconds: float = 60
    abandon_after_days: int = 30

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.default_region = require_region(self.default_region)

    @property
    def catalog_path(self) -> Path:
        return self.data_dir / "catalog.json"

    @property
    def inventory_path(self) -> Path:
        return self.data_dir / "inventory.json"

    @property
    def coupons_path(self) -> Path:
        return self.data_dir / "coupons.json"

    @property
    def discounts_path(self) -> Path:
        return self.data_dir / "discounts.json"

    @property
    def usage_path(self) -> Path:
        return self.data_dir / "store" / "discount_usage.json"

    @property
    def events_path(self) -> Path:
        return self.data_dir / "events.jsonl"


def load_config(data_dir: Path) -> Config:
    data_dir = Path(data_dir)
    values: dict = {}
    path = data_dir / "shop.json"
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Config)} - {"data_dir"}
        values = {k: v for k, v in raw.items() if k in known}
    region = os.environ.get("SHOPCART_REGION")
    if region:
        values["default_region"] = region
    return Config(data_dir=data_dir, **values)
