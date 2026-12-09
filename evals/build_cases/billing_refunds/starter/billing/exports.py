"""CSV export of the ledger for the accountants (one row per posting)."""

from __future__ import annotations

import csv
import io
import os

from .fsutil import atomic_write_text
from .ledger import check_entry

COLUMNS = ("entry_id", "at", "kind", "invoice_id", "customer_id", "currency", "account", "debit_cents", "credit_cents", "memo")


def ledger_rows(svc) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with svc.store.lock:
        for entry in svc.store.ledger:
            check_entry(entry)
            for posting in entry.postings:
                rows.append(
                    {
                        "entry_id": entry.entry_id,
                        "at": entry.at.isoformat(),
                        "kind": entry.kind,
                        "invoice_id": entry.invoice_id,
                        "customer_id": entry.customer_id,
                        "currency": entry.currency,
                        "account": posting.account,
                        "debit_cents": posting.debit_cents,
                        "credit_cents": posting.credit_cents,
                        "memo": entry.memo,
                    }
                )
    return rows


def ledger_csv(svc) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(ledger_rows(svc))
    return buffer.getvalue()


def export_ledger(svc, path: str | os.PathLike[str]) -> None:
    atomic_write_text(path, ledger_csv(svc))
