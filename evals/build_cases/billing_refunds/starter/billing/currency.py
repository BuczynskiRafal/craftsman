"""Supported currencies.

Every currency code that enters the library through a public method goes through
:func:`normalize_currency` first (clients send ``"usd"``, ``" EUR"``...). Codes are compared
only after normalisation, and a mismatch between two normalised codes is a
``CurrencyMismatch``, not a generic ``ValidationError``: the gateway shows a dedicated message
for it.

All supported currencies have two minor-unit digits, so amounts are always integer cents.
"""

from __future__ import annotations

from .errors import CurrencyMismatch, ValidationError

SUPPORTED = ("USD", "EUR", "GBP", "PLN", "CHF")


def normalize_currency(code: object) -> str:
    if not isinstance(code, str):
        raise ValidationError("currency must be a string")
    norm = code.strip().upper()
    if norm not in SUPPORTED:
        raise ValidationError(f"unsupported currency {code!r}")
    return norm


def require_same(expected: str, got: object) -> str:
    """Normalise ``got`` and check it equals the (already normalised) ``expected`` code."""
    norm = normalize_currency(got)
    if norm != expected:
        raise CurrencyMismatch(expected, norm)
    return norm
