"""Double-entry ledger.

Invariants (enforced by :meth:`Ledger.post`; ``reports.py``, ``exports.py`` and the month-end
close rely on them):

1. Every entry balances: the sum of debits equals the sum of credits, in one currency.
2. Amounts are non-negative int cents; a posting is either a debit or a credit, never both,
   never zero.
3. Accounts come from the chart below.
4. Entries are append-only. A correction is a new entry that reverses the original postings
   account by account (see ``invoices.void_invoice``); nothing edits or deletes an entry.
5. Every entry carries the clock time of the business event in ``at``; reports cut periods on
   it.

Chart of accounts::

    cash                 asset      debit = money in, credit = money out
    receivable           asset      what customers still owe on issued invoices
    revenue:<product>    income     credit = sale, debit = reduction of a sale
    tax_payable:<code>   liability  credit = tax charged, debit = tax no longer owed

Issuing an invoice debits ``receivable`` with the invoice total and credits each line's net
amount to ``revenue:<product>`` and its tax to ``tax_payable:<tax_code>``. A payment debits
``cash`` and credits ``receivable``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime

from .errors import InvariantViolation
from .ids import next_id
from .models import LedgerEntry, Posting

ACCOUNT_PREFIXES = ("revenue:", "tax_payable:")
PLAIN_ACCOUNTS = ("cash", "receivable")


def valid_account(account: str) -> bool:
    if account in PLAIN_ACCOUNTS:
        return True
    return any(account.startswith(prefix) and len(account) > len(prefix) for prefix in ACCOUNT_PREFIXES)


def merge_postings(postings: Iterable[Posting]) -> tuple[Posting, ...]:
    """Combine postings per account and side, dropping zero amounts, in first-seen order."""
    debits: dict[str, int] = defaultdict(int)
    credits: dict[str, int] = defaultdict(int)
    order: list[tuple[str, str]] = []
    for posting in postings:
        if posting.debit_cents:
            if (posting.account, "d") not in order:
                order.append((posting.account, "d"))
            debits[posting.account] += posting.debit_cents
        if posting.credit_cents:
            if (posting.account, "c") not in order:
                order.append((posting.account, "c"))
            credits[posting.account] += posting.credit_cents
    merged = []
    for account, side in order:
        amount = debits[account] if side == "d" else credits[account]
        if amount:
            merged.append(Posting(account, debit_cents=amount) if side == "d" else Posting(account, credit_cents=amount))
    return tuple(merged)


class Ledger:
    def __init__(self, store) -> None:
        self.store = store

    def post(
        self,
        kind: str,
        *,
        at: datetime,
        currency: str,
        postings: Iterable[Posting],
        invoice_id: str = "",
        customer_id: str = "",
        memo: str = "",
    ) -> LedgerEntry:
        postings = merge_postings(postings)
        entry = LedgerEntry(
            entry_id=next_id(self.store, "le"),
            at=at,
            kind=kind,
            currency=currency,
            postings=postings,
            invoice_id=invoice_id,
            customer_id=customer_id,
            memo=memo,
        )
        check_entry(entry)
        self.store.ledger.append(entry)
        return entry

    def entries(
        self,
        *,
        invoice_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        currency: str | None = None,
    ) -> list[LedgerEntry]:
        out = []
        for entry in self.store.ledger:
            if invoice_id is not None and entry.invoice_id != invoice_id:
                continue
            if currency is not None and entry.currency != currency:
                continue
            if start is not None and entry.at < start:
                continue
            if end is not None and entry.at >= end:
                continue
            out.append(entry)
        return out

    def balance(self, account: str, **filters) -> int:
        """Debits minus credits on ``account`` over the entries selected by ``filters``."""
        total = 0
        for entry in self.entries(**filters):
            for posting in entry.postings:
                if posting.account == account:
                    total += posting.debit_cents - posting.credit_cents
        return total

    def balances(self, **filters) -> dict[str, int]:
        totals: dict[str, int] = defaultdict(int)
        for entry in self.entries(**filters):
            for posting in entry.postings:
                totals[posting.account] += posting.debit_cents - posting.credit_cents
        return dict(totals)

    def trial_balance(self) -> dict[str, int]:
        """Per currency, debits minus credits over the whole ledger. Always zero when healthy."""
        totals: dict[str, int] = defaultdict(int)
        for entry in self.store.ledger:
            totals[entry.currency] += entry.debit_total - entry.credit_total
        return dict(totals)


def check_entry(entry: LedgerEntry) -> None:
    if not entry.postings:
        raise InvariantViolation(f"{entry.kind}: entry has no postings")
    for posting in entry.postings:
        if not valid_account(posting.account):
            raise InvariantViolation(f"{entry.kind}: unknown account {posting.account!r}")
        for amount in (posting.debit_cents, posting.credit_cents):
            if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
                raise InvariantViolation(f"{entry.kind}: bad amount {amount!r} on {posting.account}")
        if bool(posting.debit_cents) == bool(posting.credit_cents):
            raise InvariantViolation(f"{entry.kind}: posting on {posting.account} must be a debit or a credit")
    if entry.debit_total != entry.credit_total:
        raise InvariantViolation(
            f"{entry.kind}: unbalanced entry (debits {entry.debit_total} != credits {entry.credit_total})"
        )


def reversal(postings: Iterable[Posting]) -> list[Posting]:
    """The postings that undo ``postings`` exactly, account by account."""
    return [Posting(p.account, debit_cents=p.credit_cents, credit_cents=p.debit_cents) for p in postings]
