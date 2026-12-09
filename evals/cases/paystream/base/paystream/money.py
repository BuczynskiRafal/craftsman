"""Money helpers.

Amounts are floats in dollars that always hold a whole number of cents. Every computed amount
goes through ``round_money`` (half up, away from zero) exactly once; see CONTRIBUTING.md.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Iterable, Sequence

from paystream.errors import InvalidAmount

CENT = Decimal("0.01")
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$"}
MAX_AMOUNT = 10_000_000


def _decimal(value: float | int | str | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    # str() first: Decimal(2.675) is 2.67499999..., Decimal("2.675") is what the user meant.
    return Decimal(str(value))


def round_money(value: float | int | str | Decimal) -> float:
    """``value`` rounded to whole cents, half up (away from zero)."""
    return float(_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP))


def as_decimal(amount: float | int | str | Decimal) -> Decimal:
    """``amount`` as an exact Decimal with two places, for files and APIs that want numbers."""
    return _decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def parse_amount(text: str, *, allow_negative: bool = False) -> float:
    """Parse user input such as '12', '12.5', '$1,200.00' into dollars.

    At most two decimals are accepted; more would silently lose money. Raises InvalidAmount.
    """
    raw = text.strip().replace(",", "")
    negative = raw.startswith("-")
    if negative:
        raw = raw[1:]
    raw = raw.lstrip("$").strip()
    if not raw or raw.count(".") > 1 or not raw.replace(".", "").isdigit():
        raise InvalidAmount(f"not an amount: {text!r}")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:  # pragma: no cover - guarded by the checks above
        raise InvalidAmount(f"not an amount: {text!r}") from exc
    if value != value.quantize(CENT):
        raise InvalidAmount(f"more than two decimals: {text!r}")
    if negative and value:
        if not allow_negative:
            raise InvalidAmount(f"amount must not be negative: {text!r}")
        value = -value
    if value > MAX_AMOUNT:
        raise InvalidAmount(f"amount too large: {text!r}")
    return float(value)


def format_money(amount: float | int, currency: str = "USD") -> str:
    """'$1,234.50', '-$3.00', '€19.00' for display. Not for machine-readable output."""
    value = _decimal(round_money(amount))
    sign = "-" if value < 0 else ""
    symbol = SYMBOLS.get(currency, currency + " ")
    return f"{sign}{symbol}{abs(value):,.2f}"


def percent_of(amount: float, percent: float) -> float:
    """``percent`` % of ``amount``, rounded once."""
    return round_money(_decimal(amount) * _decimal(percent) / 100)


def sum_money(values: Iterable[float]) -> float:
    """Exact sum of amounts (floats would drift over many additions)."""
    return round_money(sum((_decimal(v) for v in values), Decimal(0)))


def allocate(amount: float, weights: Sequence[float]) -> list[float]:
    """Split ``amount`` in proportion to ``weights``; the parts add up to ``amount`` exactly.

    Each part is rounded down to cents and the cents left over go to the parts with the largest
    remainders (ties to the earlier part). Weights must not be negative.
    """
    if not weights:
        return []
    if any(w < 0 for w in weights):
        raise ValueError("weights must not be negative")
    total_cents = int(_decimal(amount).scaleb(2).to_integral_value(rounding=ROUND_HALF_UP))
    weight_sum = sum(_decimal(w) for w in weights)
    if weight_sum == 0:
        parts = [0] * len(weights)
        parts[0] = total_cents
        return [p / 100 for p in parts]
    sign = -1 if total_cents < 0 else 1
    exact = [abs(total_cents) * _decimal(w) / weight_sum for w in weights]
    floors = [int(e) for e in exact]
    left = abs(total_cents) - sum(floors)
    order = sorted(range(len(weights)), key=lambda i: (-(exact[i] - floors[i]), i))
    for i in order[:left]:
        floors[i] += 1
    return [sign * f / 100 for f in floors]


def is_zero(amount: float) -> bool:
    return abs(amount) < 0.005

