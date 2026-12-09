"""Invoice export for the accounting system (CSV) and the data warehouse (JSON).

Both formats carry amounts as plain decimal numbers with two places and no currency symbol; the
currency is a column of its own. Rows are sorted by invoice number, drafts are left out.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Iterable, TextIO

from paystream import money
from paystream.models import Invoice

COLUMNS = (
    "number",
    "invoice_id",
    "customer_id",
    "status",
    "issued_on",
    "due_on",
    "currency",
    "subtotal",
    "discount",
    "tax",
    "total",
    "paid",
    "amount_due",
)
AMOUNT_COLUMNS = ("subtotal", "discount", "tax", "total", "paid", "amount_due")


def _exportable(invoices: Iterable[Invoice]) -> list[Invoice]:
    return sorted((i for i in invoices if i.status != "draft"), key=lambda i: i.number)


def invoice_record(invoice: Invoice) -> dict[str, Any]:
    record: dict[str, Any] = {
        "number": invoice.number,
        "invoice_id": invoice.id,
        "customer_id": invoice.customer_id,
        "status": invoice.status,
        "issued_on": invoice.issued_on.isoformat() if invoice.issued_on else "",
        "due_on": invoice.due_on.isoformat() if invoice.due_on else "",
        "currency": invoice.currency,
    }
    for column in AMOUNT_COLUMNS:
        record[column] = float(money.as_decimal(getattr(invoice, column)))
    return record


def write_csv(invoices: Iterable[Invoice], out: TextIO) -> int:
    """Write the CSV export to ``out``; returns the number of rows."""
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for invoice in _exportable(invoices):
        record = invoice_record(invoice)
        for column in AMOUNT_COLUMNS:
            record[column] = f"{record[column]:.2f}"
        writer.writerow(record)
        count += 1
    return count


def to_csv(invoices: Iterable[Invoice]) -> str:
    out = io.StringIO()
    write_csv(invoices, out)
    return out.getvalue()


def to_json(invoices: Iterable[Invoice]) -> str:
    return json.dumps([invoice_record(i) for i in _exportable(invoices)], indent=2)
