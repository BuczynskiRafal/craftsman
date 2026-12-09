"""Integer-cent money arithmetic and the project's rounding rule.

House rules (see docs/ARCHITECTURE.md, "Money"):

* Amounts are ``int`` cents everywhere. Floats never touch money.
* Rounding is round-half-to-even ("banker's rounding") on exact rationals, done by
  :func:`round_half_even`. Do not use ``round()`` on floats, ``int()`` or ``//`` for money.
* Whenever one amount is split into parts that must add back up (a discount over invoice
  lines, an amount over net and tax, ...) use :func:`allocate`. It returns integer parts that
  sum exactly to the total, each within one cent of its exact proportional share. Never
  compute the parts independently, and never push "the remainder" onto the last part: the
  last part then absorbs every rounding error at once (that is how the 2029 tax-filing
  discrepancy happened, see ARCHITECTURE.md).
* When an amount is taken out of the same parts piece by piece over time, allocate each
  piece against what is still outstanding in each part, not against the original weights.
  The piece that takes out the rest then clears every part exactly instead of leaving
  one-cent residues behind (``receipts.payment_splits`` does this for payments).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from .currency import normalize_currency
from .errors import CurrencyMismatch, ValidationError


def require_cents(value: object, field: str = "amount_cents") -> int:
    """Check that ``value`` is an int number of cents (``bool`` is not an amount)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer number of cents")
    return value


def require_positive_cents(value: object, field: str = "amount_cents") -> int:
    cents = require_cents(value, field)
    if cents <= 0:
        raise ValidationError(f"{field} must be positive")
    return cents


def round_half_even(numerator: int, denominator: int) -> int:
    """``numerator / denominator`` rounded half to even, computed exactly on integers."""
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    if denominator < 0:
        numerator, denominator = -numerator, -denominator
    quotient, remainder = divmod(numerator, denominator)
    twice = 2 * remainder
    if twice > denominator or (twice == denominator and quotient % 2 == 1):
        quotient += 1
    return quotient


def percent_of(amount_cents: int, basis_points: int) -> int:
    """``amount * basis_points / 10000`` with banker's rounding (2300 bp == 23 %)."""
    require_cents(amount_cents)
    return round_half_even(amount_cents * basis_points, 10_000)


def allocate(total_cents: int, weights: Sequence[int]) -> list[int]:
    """Split ``total_cents`` over ``weights`` (largest remainder method).

    The parts always sum to ``total_cents``; each part is the floor or the ceiling of its
    exact share ``total * w / sum(weights)``. Leftover cents go to the parts with the largest
    fractional remainders, ties to the earlier part. Zero weights get nothing. A negative
    total is split like its absolute value and negated.
    """
    require_cents(total_cents, "total_cents")
    if not weights:
        raise ValidationError("allocate needs at least one weight")
    for weight in weights:
        if isinstance(weight, bool) or not isinstance(weight, int) or weight < 0:
            raise ValidationError("weights must be non-negative integers")
    weight_sum = sum(weights)
    if weight_sum == 0:
        if total_cents == 0:
            return [0] * len(weights)
        raise ValidationError("cannot allocate a non-zero amount over zero weights")
    sign = -1 if total_cents < 0 else 1
    total = abs(total_cents)
    parts = [total * w // weight_sum for w in weights]
    remainders = [total * w % weight_sum for w in weights]
    short = total - sum(parts)
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for index in order[:short]:
        parts[index] += 1
    return [sign * part for part in parts]


def format_cents(amount_cents: int, currency: str) -> str:
    """``123456, "EUR"`` -> ``"1,234.56 EUR"`` (display only)."""
    value = Decimal(require_cents(amount_cents)).scaleb(-2)
    return f"{value:,.2f} {currency}"


@dataclass(frozen=True)
class Money:
    amount_cents: int
    currency: str

    def __post_init__(self) -> None:
        require_cents(self.amount_cents)
        object.__setattr__(self, "currency", normalize_currency(self.currency))

    def _check(self, other: "Money") -> None:
        if not isinstance(other, Money):
            raise ValidationError("can only combine Money with Money")
        if other.currency != self.currency:
            raise CurrencyMismatch(self.currency, other.currency)

    def __add__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount_cents + other.amount_cents, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount_cents - other.amount_cents, self.currency)

    def __neg__(self) -> "Money":
        return Money(-self.amount_cents, self.currency)

    def is_zero(self) -> bool:
        return self.amount_cents == 0

    def allocate(self, weights: Sequence[int]) -> list["Money"]:
        return [Money(part, self.currency) for part in allocate(self.amount_cents, weights)]

    def percent(self, basis_points: int) -> "Money":
        return Money(percent_of(self.amount_cents, basis_points), self.currency)

    def format(self) -> str:
        return format_cents(self.amount_cents, self.currency)

    @classmethod
    def zero(cls, currency: str) -> "Money":
        return cls(0, currency)
