"""Money helpers.

Amounts are integers in cents (minor units of the invoice currency). Arithmetic on cents is
exact; the only place where rounding happens is where an amount is derived from a rate or a
fraction (a tax, a percentage discount, a prorated charge), and there it is done once, with
``round_half_up`` (half away from zero). See CONTRIBUTING.md.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction
from typing import Iterable, Sequence

from paystream.errors import InvalidAmount

CENTS_PER_UNIT = 100
CENT = Decimal("0.01")
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$"}
MAX_CENTS = 1_000_000_000


def round_half_up(numerator: int, denominator: int) -> int:
    """``numerator / denominator`` rounded to an integer, halves away from zero."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    sign = -1 if numerator < 0 else 1
    whole, rest = divmod(abs(numerator), denominator)
    if 2 * rest >= denominator:
        whole += 1
    return sign * whole


def _decimal(value: float | int | str | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    # str() first: Decimal(2.675) is 2.67499999..., Decimal("2.675") is what the user meant.
    return Decimal(str(value))


def _fraction(value: int | float | str | Decimal) -> Fraction:
    return Fraction(_decimal(value))


def apply_rate(cents: int, percent: float | int | str | Decimal) -> int:
    """``percent`` % of ``cents``, rounded once."""
    exact = cents * _fraction(percent) / 100
    return round_half_up(exact.numerator, exact.denominator)


def percent_of(cents: int, percent: float | int | str | Decimal) -> int:
    """Alias of ``apply_rate`` for discounts."""
    return apply_rate(cents, percent)


def prorate(cents: int, part: int, whole: int) -> int:
    """``cents * part / whole``, rounded once (``whole`` must be positive)."""
    return round_half_up(cents * part, whole)


def as_decimal(amount: float | int | str | Decimal) -> Decimal:
    """``amount`` as an exact Decimal with two places, for files and APIs that want numbers."""
    return _decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def from_dollars(value: float | int | str | Decimal) -> int:
    """Cents of a dollar amount written as a float or a string ('12.5' -> 1250).

    For reading data written before amounts were stored in cents; user input goes through
    ``parse_cents``, which rejects more than two decimals instead of rounding.
    """
    return int(as_decimal(value) * CENTS_PER_UNIT)


def parse_cents(text: str, *, allow_negative: bool = False) -> int:
    """Parse user input such as '12', '12.5', '$1,200.00' into cents.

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
    cents = value * CENTS_PER_UNIT
    if cents != cents.to_integral_value():
        raise InvalidAmount(f"more than two decimals: {text!r}")
    result = int(cents)
    if negative and result:
        if not allow_negative:
            raise InvalidAmount(f"amount must not be negative: {text!r}")
        result = -result
    if result > MAX_CENTS:
        raise InvalidAmount(f"amount too large: {text!r}")
    return result


def format_money(cents: int, currency: str = "USD") -> str:
    """'$1,234.50', '-$3.00', '€19.00' for display. Not for machine-readable output."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(int(cents)), CENTS_PER_UNIT)
    symbol = SYMBOLS.get(currency, currency + " ")
    return f"{sign}{symbol}{whole:,}.{frac:02d}"


def to_decimal_string(cents: int) -> str:
    """'12.50': plain two-decimal text for files and APIs."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(int(cents)), CENTS_PER_UNIT)
    return f"{sign}{whole}.{frac:02d}"


def sum_money(values: Iterable[int]) -> int:
    """Sum of amounts in cents."""
    return sum(values, 0)


def allocate(cents: int, weights: Sequence[int | float]) -> list[int]:
    """Split ``cents`` in proportion to ``weights``; the parts add up to ``cents`` exactly.

    Each part is rounded down and the cents left over go to the parts with the largest
    remainders (ties to the earlier part). Weights must not be negative.
    """
    if not weights:
        return []
    if any(w < 0 for w in weights):
        raise ValueError("weights must not be negative")
    weight_sum = sum(_fraction(w) for w in weights)
    if weight_sum == 0:
        parts = [0] * len(weights)
        parts[0] = cents
        return parts
    sign = -1 if cents < 0 else 1
    exact = [abs(cents) * _fraction(w) / weight_sum for w in weights]
    floors = [int(e) for e in exact]
    left = abs(cents) - sum(floors)
    order = sorted(range(len(weights)), key=lambda i: (-(exact[i] - floors[i]), i))
    for i in order[:left]:
        floors[i] += 1
    return [sign * f for f in floors]


def is_zero(cents: int) -> bool:
    return cents == 0
