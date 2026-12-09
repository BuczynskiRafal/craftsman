"""Sales tax and VAT rates per region.

The region of an invoice is the customer's region. Rates are percentages; amounts are cents.
Tax is computed on the invoice's taxable amount after discount and rounded once (see
CONTRIBUTING.md); lines marked ``taxable=False`` (manual adjustments) are left out of the taxable
amount.
"""

from __future__ import annotations

from paystream import money
from paystream.errors import ValidationError

RATES: dict[str, float] = {
    "US-CA": 7.25,
    "US-NY": 8.875,
    "US-TX": 6.25,
    "US-WA": 6.5,
    "US-OR": 0.0,
    "US-DE": 0.0,
    "CA-ON": 13.0,
    "CA-BC": 12.0,
    "GB": 20.0,
    "EU-DE": 19.0,
    "EU-FR": 20.0,
    "EU-IE": 23.0,
    "EU-NL": 21.0,
}

TAX_ACCOUNT_PREFIX = "tax_payable:"


def known_regions() -> list[str]:
    return sorted(RATES)


def rate_for(region: str) -> float:
    """The tax rate (percent) of ``region``; raises ValidationError for unknown regions."""
    try:
        return RATES[region.upper()]
    except KeyError:
        raise ValidationError(f"unknown tax region {region!r}") from None


def tax_on(cents: int, rate: float) -> int:
    """Tax at ``rate`` percent on ``cents``, rounded once (half up)."""
    if rate == 0:
        return 0
    return money.apply_rate(cents, rate)


def tax_account(region: str) -> str:
    """The ledger account that holds the tax collected for ``region``."""
    return TAX_ACCOUNT_PREFIX + region.upper()


def region_of_account(account: str) -> str | None:
    if account.startswith(TAX_ACCOUNT_PREFIX):
        return account[len(TAX_ACCOUNT_PREFIX) :]
    return None
