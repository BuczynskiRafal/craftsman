"""Tax codes.

Rates are integer basis points (2300 == 23 %). Tax is computed per invoice line on the
line's net amount with :func:`billing.money.percent_of` (banker's rounding) when the invoice
is issued, and stored on the line. The tax of an issued invoice is never recomputed: rates
change, issued documents do not.

Every tax code has its own liability account ``tax_payable:<code>`` in the ledger; the
monthly tax filing (``reports.revenue_report(...).tax``) is read from those accounts.
"""

from __future__ import annotations

from .errors import ValidationError
from .money import percent_of

RATES_BP = {
    "standard": 2300,
    "reduced": 800,
    "books": 500,
    "zero": 0,
}


def parse_tax_code(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("tax_code must be a string")
    code = value.strip().lower()
    if code not in RATES_BP:
        raise ValidationError(f"unknown tax code {value!r}")
    return code


def tax_for(net_cents: int, code: str) -> int:
    return percent_of(net_cents, RATES_BP[code])


def tax_account(code: str) -> str:
    return f"tax_payable:{code}"
