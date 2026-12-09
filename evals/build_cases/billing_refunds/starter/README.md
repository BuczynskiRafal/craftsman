# billing

Billing library behind the customer portal and finance's month-end close: customers,
invoices in integer cents, payments with idempotency keys, a double-entry ledger, and the
reports built on it (revenue report, customer statements, dunning, cash-basis VAT, ledger CSV
export).

```python
from datetime import datetime, timezone
from billing import BillingService, FrozenClock
from billing.reports import revenue_report
from billing.clock import month_bounds

svc = BillingService(clock=FrozenClock(datetime(2031, 3, 2, tzinfo=timezone.utc)))
cus = svc.create_customer("Acme", "ap@acme.test", currency="EUR")
inv = svc.create_invoice(cus.customer_id, [{"product": "pro", "quantity": 2, "unit_price_cents": 4900}])
svc.issue_invoice(inv.invoice_id)
svc.record_payment(inv.invoice_id, inv.total_cents, currency="eur", idempotency_key="pay-1")
print(revenue_report(svc, *month_bounds(2031, 3), currency="EUR").net_revenue_cents)
```

CLI: `python -m billing report state.json --month 2031-03`.

Run the tests with `python3 -m unittest`. See `docs/ARCHITECTURE.md` and `CONTRIBUTING.md`.
