"""Input validation shared by the services, the API and the CLI.

Each ``require_*`` helper returns the normalised value or raises
:class:`~shopcart.errors.ValidationError`. Services validate their own arguments; the API does
not repeat the checks.
"""

from __future__ import annotations

import re

from shopcart.errors import ValidationError

MAX_QUANTITY = 99
_SKU = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,23}$")
_ACCOUNT_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,31}$")
_CODE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,23}$")
_REGION = re.compile(r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")


def require_sku(sku: str) -> str:
    value = (sku or "").strip().upper()
    if not _SKU.match(value):
        raise ValidationError(f"bad sku: {sku!r}")
    return value


def require_quantity(quantity: int, *, allow_zero: bool = False) -> int:
    """A whole number of items, 1..MAX_QUANTITY (0 too when ``allow_zero``)."""
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValidationError(f"quantity must be a whole number: {quantity!r}")
    low = 0 if allow_zero else 1
    if not low <= quantity <= MAX_QUANTITY:
        raise ValidationError(f"quantity must be between {low} and {MAX_QUANTITY}: {quantity}")
    return quantity


def require_account_id(account_id: str) -> str:
    value = (account_id or "").strip().lower()
    if not _ACCOUNT_ID.match(value):
        raise ValidationError(f"bad account id: {account_id!r}")
    return value


def require_code(code: str) -> str:
    """Discount codes are case insensitive; the canonical form is upper case."""
    value = (code or "").strip().upper()
    if not _CODE.match(value):
        raise ValidationError(f"bad code: {code!r}")
    return value


def require_region(region: str) -> str:
    value = (region or "").strip().upper()
    if not _REGION.match(value):
        raise ValidationError(f"bad region: {region!r}")
    return value


def optional_count(value: int | str | None, what: str) -> int | None:
    """A count that may be left out: None when it is missing (None, or an empty value from the
    command line), otherwise a whole number of at least 0."""
    if not value:
        return None
    if isinstance(value, str):
        try:
            value = int(value.strip(), 10)
        except ValueError:
            raise ValidationError(f"{what} must be a whole number: {value!r}") from None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{what} must be a whole number of at least 0: {value!r}")
    return value


def require_count(value: int, what: str) -> int:
    """A whole number of at least 0 (limits, buy/get counts in discount rules)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{what} must be a whole number of at least 0: {value!r}")
    return value


def parse_quantity_text(text: str, *, allow_zero: bool = False) -> int:
    """Parse a quantity typed on the command line."""
    try:
        number = int(str(text).strip(), 10)
    except ValueError:
        raise ValidationError(f"quantity must be a whole number: {text!r}") from None
    return require_quantity(number, allow_zero=allow_zero)
