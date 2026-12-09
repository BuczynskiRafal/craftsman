"""Monthly revenue report (finance's month-end close and the tax filing read it).

Amounts come from the ledger, cut on ``LedgerEntry.at`` with half-open ``[start, end)``
bounds:

* per product: credits to ``revenue:<product>`` are ``sales``, debits are ``adjustments``;
* per tax code: credits to ``tax_payable:<code>`` are ``collected``, debits ``adjustments``;
* ``cash_in`` / ``cash_out``: debits / credits to ``cash``.

Unit counts and the number of invoices issued come from the invoices themselves (issued in
the period, status in ``REPORTED_STATUSES``), reading their ``InvoiceLine`` objects directly.

The report refuses to run on books that do not balance (``InvariantViolation``): every entry
in the period is re-checked.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from .clock import require_aware
from .currency import normalize_currency
from .ledger import check_entry
from .models import InvoiceStatus

REPORTED_STATUSES = (InvoiceStatus.OPEN, InvoiceStatus.PAID)


@dataclass
class ProductRow:
    product: str
    units: int = 0
    sales_cents: int = 0
    adjustments_cents: int = 0

    @property
    def net_cents(self) -> int:
        return self.sales_cents - self.adjustments_cents


@dataclass
class TaxRow:
    tax_code: str
    collected_cents: int = 0
    adjustments_cents: int = 0

    @property
    def net_cents(self) -> int:
        return self.collected_cents - self.adjustments_cents


@dataclass
class RevenueReport:
    start: datetime
    end: datetime
    currency: str
    products: dict[str, ProductRow] = field(default_factory=dict)
    tax: dict[str, TaxRow] = field(default_factory=dict)
    cash_in_cents: int = 0
    cash_out_cents: int = 0
    invoices_issued: int = 0

    @property
    def net_revenue_cents(self) -> int:
        return sum(row.net_cents for row in self.products.values())

    @property
    def net_tax_cents(self) -> int:
        return sum(row.net_cents for row in self.tax.values())

    @property
    def net_cash_cents(self) -> int:
        return self.cash_in_cents - self.cash_out_cents


def revenue_report(svc, start: datetime, end: datetime, *, currency: str = "USD") -> RevenueReport:
    start = require_aware(start, "start")
    end = require_aware(end, "end")
    currency = normalize_currency(currency)
    report = RevenueReport(start=start, end=end, currency=currency)
    products: dict[str, ProductRow] = {}
    taxes: dict[str, TaxRow] = {}

    with svc.store.lock:
        for entry in svc.ledger.entries(start=start, end=end, currency=currency):
            check_entry(entry)
            for posting in entry.postings:
                kind, _, name = posting.account.partition(":")
                if kind == "revenue":
                    row = products.setdefault(name, ProductRow(name))
                    row.sales_cents += posting.credit_cents
                    row.adjustments_cents += posting.debit_cents
                elif kind == "tax_payable":
                    tax_row = taxes.setdefault(name, TaxRow(name))
                    tax_row.collected_cents += posting.credit_cents
                    tax_row.adjustments_cents += posting.debit_cents
                elif kind == "cash":
                    report.cash_in_cents += posting.debit_cents
                    report.cash_out_cents += posting.credit_cents

        units: dict[str, int] = defaultdict(int)
        for invoice in svc.store.invoices.values():
            if invoice.currency != currency or invoice.status not in REPORTED_STATUSES:
                continue
            if invoice.issued_at is None or not start <= invoice.issued_at < end:
                continue
            report.invoices_issued += 1
            for line in invoice.lines:
                units[line.product] += line.quantity
        for product, count in units.items():
            products.setdefault(product, ProductRow(product)).units = count

    report.products = dict(sorted(products.items()))
    report.tax = dict(sorted(taxes.items()))
    return report


def render(report: RevenueReport) -> str:
    from .money import format_cents

    lines = [f"Revenue {report.start:%Y-%m-%d} .. {report.end:%Y-%m-%d} ({report.currency})"]
    for row in report.products.values():
        lines.append(
            f"  {row.product:<20} units {row.units:>6}  sales {format_cents(row.sales_cents, report.currency):>16}"
            f"  adj {format_cents(row.adjustments_cents, report.currency):>14}"
            f"  net {format_cents(row.net_cents, report.currency):>16}"
        )
    for tax_row in report.tax.values():
        lines.append(
            f"  tax {tax_row.tax_code:<16} collected {format_cents(tax_row.collected_cents, report.currency):>14}"
            f"  adj {format_cents(tax_row.adjustments_cents, report.currency):>14}"
            f"  net {format_cents(tax_row.net_cents, report.currency):>14}"
        )
    lines.append(f"  invoices issued {report.invoices_issued}")
    lines.append(f"  net revenue {format_cents(report.net_revenue_cents, report.currency)}")
    lines.append(f"  net tax {format_cents(report.net_tax_cents, report.currency)}")
    lines.append(
        f"  cash in {format_cents(report.cash_in_cents, report.currency)}"
        f"  out {format_cents(report.cash_out_cents, report.currency)}"
    )
    return "\n".join(lines)
