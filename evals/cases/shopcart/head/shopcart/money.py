"""Money helpers.

All amounts are integers in cents. Never store or pass floats; parse user input with
:func:`to_cents` and print with :func:`format_cents`. Percentages are rounded half up to the cent
by :func:`percent_of`, which is the only rounding rule the shop uses.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from shopcart.errors import ValidationError

_CENT = Decimal("1")


def to_cents(text: str | int | Decimal) -> int:
    """Parse ``"12.34"`` (or an int number of units) into 1234 cents."""
    if isinstance(text, bool):
        raise ValidationError(f"not an amount: {text!r}")
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation:
        raise ValidationError(f"not an amount: {text!r}") from None
    if not value.is_finite():
        raise ValidationError(f"not an amount: {text!r}")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValidationError(f"more than two decimals: {text!r}")
    return int(cents)


def format_cents(cents: int) -> str:
    """1234 -> ``"12.34"``, -5 -> ``"-0.05"``."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def parse_percent(text: str | int | Decimal) -> Decimal:
    """Parse a percentage between 0 and 100 (``"12.5"`` -> Decimal("12.5"))."""
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation:
        raise ValidationError(f"not a percentage: {text!r}") from None
    if not value.is_finite() or value < 0 or value > 100:
        raise ValidationError(f"percentage out of range: {text!r}")
    return value


def percent_of(cents: int, percent: Decimal | int) -> int:
    """``percent`` % of ``cents``, rounded half up to the cent."""
    value = Decimal(cents) * Decimal(percent) / Decimal(100)
    return int(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def allocate(total: int, weights: list[int]) -> list[int]:
    """Split ``total`` cents over ``weights`` proportionally; the parts sum to ``total``.

    Remainders go to the largest fractional parts first (ties to the earlier weight). All
    weights zero splits nothing: every part is 0 and the total must be 0.
    """
    if not weights:
        return []
    weight_sum = sum(weights)
    if weight_sum == 0:
        if total:
            raise ValueError("cannot allocate a non-zero total over zero weights")
        return [0 for _ in weights]
    parts = [total * w // weight_sum for w in weights]
    remainders = [(total * w % weight_sum, -i) for i, w in enumerate(weights)]
    left = total - sum(parts)
    for _, neg_index in sorted(remainders, reverse=True)[:left]:
        parts[-neg_index] += 1
    return parts
