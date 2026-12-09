# Contributing to paystream

paystream is the billing service behind the subscription products: plans, subscriptions,
proration, invoices, tax, payments, refunds, dunning, a double-entry ledger and the reports
finance pulls every month. It is a plain Python package (standard library only) with a small CLI.

## Running

```bash
python3 -m paystream --data ./billing.json plans list
python3 -B -m unittest          # the whole suite, from the repository root
```

## Conventions

- **Money.** Amounts are integers in cents everywhere: in the models, the ledger, the store and
  between functions. Amounts derived from a rate or a fraction (tax, percentage discounts,
  proration) are rounded with `money.round_half_up` (half away from zero) through
  `money.apply_rate` and `money.prorate`. Never call `round()` on money: Python rounds half to
  even. Parse user input with `money.parse_cents` and show amounts with `money.format_money`;
  files and APIs that want a decimal string get `money.to_decimal_string`. Data written before
  2.0 held dollars; `Store.load` converts it.
- **One rounding per computed amount.** A computed amount (a discount, a tax, a prorated charge) is
  rounded once, at the point it is computed, and never re-derived somewhere else. Tax is computed
  on the invoice's taxable amount after discount and rounded once per invoice.
- **Splitting an amount.** When an amount has to be split (a discount across invoice lines, a
  refund across accounts) use `money.allocate`: the parts always add up to the whole.
- **Dates.** Billing works on calendar dates (`datetime.date`), never on datetimes. A `Period`
  includes its start date and excludes its end date. Code that needs "today" takes a `clock`
  argument (`clock.SystemClock` in the CLI, `clock.FixedClock` in tests).
- **Ledger.** Every state change that moves money posts a balanced journal entry through
  `posting.py`; nothing else builds ledger legs. A leg is a signed number of cents, debits
  positive and credits negative, and `Ledger.balance` returns that signed sum. `Ledger.post`
  refuses unbalanced entries and entries dated before the lock date (`ledger lock`). A failure
  to post must abort the operation: the store is only saved after the entry is posted.
- **Errors.** Raise subclasses of `errors.PaystreamError`; the CLI prints them and exits with
  status 2. Do not catch broad exceptions to keep going.
- **Store.** All state lives in one JSON document (`store.py`). Writes go through `Store.save`,
  which writes a temporary file and renames it. When the document format changes, bump
  `FORMAT_VERSION` and teach `Store.load` to read the older format.
- **Tests.** `unittest`, no network, no sleeping. Use `tests/helpers.py` to build a store with a
  catalog, customers and a fixed clock.

## Layout

| Module | What it does |
| :--- | :--- |
| `money.py` | rounding, parsing, formatting and splitting of amounts |
| `periods.py` | billing periods and month arithmetic |
| `catalog.py` | plans, add-ons and coupons, built in or loaded from a JSON file |
| `coupons.py` | which coupon applies to an invoice and how much it takes off |
| `tax.py` | tax rates per region |
| `proration.py` | charges and credits when a subscription changes mid-period |
| `invoices.py` | building, finalizing and voiding invoices |
| `ledger.py`, `posting.py` | the double-entry ledger and the entries each operation posts |
| `payments.py`, `refunds.py`, `dunning.py` | money coming in and going out |
| `credit_notes.py` | crediting part of an invoice back to the customer |
| `gateway.py` | the card gateway client (HTTP, or an in-memory sandbox) |
| `subscriptions.py`, `renewals.py` | subscription lifecycle |
| `aging.py`, `mrr.py`, `taxreport.py`, `export.py` | reports and exports used by finance |
| `notifications.py` | the text of the emails sent to customers |
| `store.py` | persistence |
| `cli.py` | the command line |
