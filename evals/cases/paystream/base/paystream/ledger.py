"""A small double-entry ledger.

Every journal entry has legs; each leg debits or credits one account. ``Ledger.post`` refuses an
entry whose debits and credits differ, that names an account outside the chart, or that is dated
before the lock date. Only ``posting.py`` builds entries (see CONTRIBUTING.md).

Account names are ``<type key>`` or ``<type key>:<detail>`` (``revenue:subscriptions``,
``tax_payable:US-CA``). ``Ledger.balance`` returns the balance in the account's normal direction:
debits minus credits for assets, expenses and contra-revenue, credits minus debits for liabilities
and revenue. A healthy ledger therefore shows positive balances everywhere.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Iterable

from paystream import money
from paystream.errors import PeriodClosed, UnbalancedEntry, UnknownAccount, ValidationError

CASH = "cash"
RECEIVABLE = "accounts_receivable"
CUSTOMER_CREDIT = "customer_credit"
DISCOUNTS = "discounts"
REFUNDS = "refunds"
BAD_DEBT = "bad_debt"

ACCOUNT_TYPES = {
    "cash": "asset",
    "accounts_receivable": "asset",
    "customer_credit": "liability",
    "tax_payable": "liability",
    "revenue": "revenue",
    "discounts": "contra_revenue",
    "refunds": "contra_revenue",
    "bad_debt": "expense",
}
DEBIT_NORMAL = ("asset", "expense", "contra_revenue")


def account_type(account: str) -> str:
    key = account.split(":", 1)[0]
    try:
        return ACCOUNT_TYPES[key]
    except KeyError:
        raise UnknownAccount(f"unknown account {account!r}") from None


@dataclass(frozen=True)
class Leg:
    account: str
    debit: float = 0.0
    credit: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"account": self.account, "debit": self.debit, "credit": self.credit}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Leg":
        return cls(data["account"], data.get("debit", 0.0), data.get("credit", 0.0))


@dataclass
class Entry:
    id: str
    on: dt.date
    memo: str
    legs: list[Leg] = field(default_factory=list)
    ref: str = ""

    def total_debits(self) -> float:
        return money.sum_money(leg.debit for leg in self.legs)

    def total_credits(self) -> float:
        return money.sum_money(leg.credit for leg in self.legs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "on": self.on.isoformat(),
            "memo": self.memo,
            "legs": [leg.to_dict() for leg in self.legs],
            "ref": self.ref,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Entry":
        return cls(
            id=data["id"],
            on=dt.date.fromisoformat(data["on"]),
            memo=data.get("memo", ""),
            legs=[Leg.from_dict(leg) for leg in data.get("legs", [])],
            ref=data.get("ref", ""),
        )


class Ledger:
    def __init__(self, entries: Iterable[Entry] = (), locked_before: dt.date | None = None) -> None:
        self.entries: list[Entry] = list(entries)
        self.locked_before = locked_before

    def post(self, entry: Entry) -> Entry:
        if not entry.legs:
            raise ValidationError(f"entry {entry.id} has no legs")
        for leg in entry.legs:
            account_type(leg.account)
            if leg.debit < 0 or leg.credit < 0 or (leg.debit and leg.credit):
                raise ValidationError(f"entry {entry.id}: leg {leg} must debit or credit a positive amount")
        if not money.is_zero(entry.total_debits() - entry.total_credits()):
            raise UnbalancedEntry(
                f"entry {entry.id} ({entry.memo}): debits {entry.total_debits():.2f} "
                f"!= credits {entry.total_credits():.2f}"
            )
        if self.locked_before is not None and entry.on < self.locked_before:
            raise PeriodClosed(f"entry {entry.id} is dated {entry.on}, the ledger is locked before {self.locked_before}")
        self.entries.append(entry)
        return entry

    def lock(self, before: dt.date) -> None:
        """Refuse entries dated before ``before`` from now on. The lock never moves back."""
        if self.locked_before is not None and before < self.locked_before:
            raise ValidationError(f"the ledger is already locked before {self.locked_before}")
        self.locked_before = before

    def accounts(self) -> list[str]:
        return sorted({leg.account for entry in self.entries for leg in entry.legs})

    def balance(self, account: str, until: dt.date | None = None) -> float:
        """Balance of ``account`` in its normal direction (see the module docstring)."""
        debits = money.sum_money(
            leg.debit
            for entry in self.entries
            if until is None or entry.on <= until
            for leg in entry.legs
            if leg.account == account
        )
        credits = money.sum_money(
            leg.credit
            for entry in self.entries
            if until is None or entry.on <= until
            for leg in entry.legs
            if leg.account == account
        )
        if account_type(account) in DEBIT_NORMAL:
            return money.round_money(debits - credits)
        return money.round_money(credits - debits)

    def balances(self, prefix: str = "") -> dict[str, float]:
        return {a: self.balance(a) for a in self.accounts() if a.startswith(prefix)}

    def entries_for(self, ref: str) -> list[Entry]:
        return [entry for entry in self.entries if entry.ref == ref]

    def is_balanced(self) -> bool:
        debits = money.sum_money(e.total_debits() for e in self.entries)
        credits = money.sum_money(e.total_credits() for e in self.entries)
        return money.is_zero(debits - credits)

    def to_dict(self) -> dict[str, Any]:
        return {
            "locked_before": self.locked_before.isoformat() if self.locked_before else None,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Ledger":
        locked = data.get("locked_before")
        return cls(
            [Entry.from_dict(e) for e in data.get("entries", [])],
            dt.date.fromisoformat(locked) if locked else None,
        )
