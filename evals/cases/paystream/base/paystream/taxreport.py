"""Tax remittance report: how much tax was collected per region and has to be paid over.

The tax collected for a region is the balance of its ``tax_payable:<region>`` account in the
ledger up to the report date. Regions whose balance is zero or negative (more credited back than
collected) have nothing to remit and are left out.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Protocol

from paystream import tax


class BalanceSource(Protocol):
    def accounts(self) -> list[str]: ...

    def balance(self, account: str, until: dt.date | None = None) -> float: ...


@dataclass(frozen=True)
class TaxLine:
    region: str
    rate: float
    collected: float


def tax_lines(ledger: BalanceSource, until: dt.date | None = None) -> list[TaxLine]:
    lines = []
    for account in ledger.accounts():
        region = tax.region_of_account(account)
        if region is None:
            continue
        collected = ledger.balance(account, until)
        if collected <= 0:
            continue
        lines.append(TaxLine(region, tax.rate_for(region), collected))
    return sorted(lines, key=lambda line: line.region)


def total_due(lines: list[TaxLine]) -> float:
    return sum(line.collected for line in lines)
