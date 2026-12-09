"""Settings, read from a JSON file (``--config``) with defaults for everything.

    {"currency": "USD", "invoice_due_days": 14, "dunning_retry_days": [1, 3, 7],
     "min_dunning_amount": "1.00", "catalog": "plans.json", "gateway": "sandbox"}

Amounts in the file are written in currency units ("1.00") and kept in cents.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from paystream import money
from paystream.errors import InvalidAmount, ValidationError


@dataclass
class Settings:
    currency: str = "USD"
    invoice_due_days: int = 14
    dunning_retry_days: tuple[int, ...] = (1, 3, 7)
    min_dunning_cents: int = 100  # open balances below this are not charged automatically
    catalog_path: Path | None = None
    gateway: str = "sandbox"  # "sandbox" or "http"
    gateway_url: str = ""
    gateway_key_env: str = "PAYSTREAM_GATEWAY_KEY"
    extra: dict[str, Any] = field(default_factory=dict)


def _positive_int(value: Any, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValidationError(f"{what} must be a positive integer, got {value!r}")
    return value


def from_dict(data: dict[str, Any], base_dir: Path | None = None) -> Settings:
    settings = Settings()
    known = {"currency", "invoice_due_days", "dunning_retry_days", "min_dunning_amount", "catalog",
             "gateway", "gateway_url", "gateway_key_env"}
    if "currency" in data:
        settings.currency = str(data["currency"]).upper()
    if "invoice_due_days" in data:
        settings.invoice_due_days = _positive_int(data["invoice_due_days"], "invoice_due_days")
    if "dunning_retry_days" in data:
        days = tuple(_positive_int(d, "dunning_retry_days") for d in data["dunning_retry_days"])
        if list(days) != sorted(days):
            raise ValidationError("dunning_retry_days must be increasing")
        settings.dunning_retry_days = days
    if "min_dunning_amount" in data:
        try:
            settings.min_dunning_cents = money.parse_cents(str(data["min_dunning_amount"]))
        except InvalidAmount as exc:
            raise ValidationError(f"min_dunning_amount: {exc}") from None
    if data.get("catalog"):
        path = Path(data["catalog"])
        settings.catalog_path = path if path.is_absolute() or base_dir is None else base_dir / path
    if "gateway" in data:
        if data["gateway"] not in ("sandbox", "http"):
            raise ValidationError(f"unknown gateway {data['gateway']!r}")
        settings.gateway = data["gateway"]
    settings.gateway_url = str(data.get("gateway_url", ""))
    settings.gateway_key_env = str(data.get("gateway_key_env", settings.gateway_key_env))
    settings.extra = {k: v for k, v in data.items() if k not in known}
    return settings


def load(path: Path | None) -> Settings:
    if path is None:
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{path}: {exc}") from None
    return from_dict(data, path.parent)
