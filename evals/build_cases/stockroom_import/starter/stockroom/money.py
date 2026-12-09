"""Money helpers.

Prices are stored as integer cents (``unit_cost_cents``). Never use ``float``
for money: ``int(float("0.29") * 100)`` is 28. Text from users or suppliers is
parsed with :func:`parse_money`, which rounds half-up to whole cents (supplier
price lists carry fractional cents, e.g. ``1.005``).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .errors import ValidationError

_CENT = Decimal("0.01")


def parse_money(text: str) -> int:
    """Parse ``"12.50"`` / ``"12,50"`` / ``"$12.5"`` into cents (1250).

    >>> parse_money("1.005")
    101
    """
    cleaned = str(text).strip().replace("$", "").replace(" ", "")
    if cleaned.count(",") == 1 and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValidationError(f"not a money amount: {text!r}") from None
    if not value.is_finite():
        raise ValidationError(f"not a money amount: {text!r}")
    if value < 0:
        raise ValidationError(f"negative amount: {text!r}")
    return int((value.quantize(_CENT, rounding=ROUND_HALF_UP) * 100).to_integral_value())


def format_money(cents: int) -> str:
    """Format cents as ``"12.50"`` (no currency sign)."""
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def extend(unit_cents: int, quantity: int) -> int:
    """Value of ``quantity`` units at ``unit_cents`` each."""
    return int(unit_cents) * int(quantity)
