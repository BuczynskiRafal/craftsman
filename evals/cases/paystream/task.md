# Money in integer cents, and credit notes

Finance keeps finding one-cent differences between invoices, the ledger and their own sheets. The
root cause is that every amount is a float in dollars and gets re-rounded in a dozen places. This PR
moves the whole service to integer cents and adds credit notes, which support has been asking for.

## Integer cents

- `money.py` is rewritten around cents: `parse_cents` (user input, still rejects more than two
  decimals), `format_money(cents)`, `to_decimal_string`, `apply_rate` / `percent_of` for rates,
  `prorate` for fractions of a period, `allocate` for splitting, and one rounding rule,
  `round_half_up` (half away from zero). `round_money` and `parse_amount` are gone.
- Models, catalog prices, coupons, tax, proration, invoices, payments, refunds, dunning settings
  (`min_dunning_amount` in the settings file is now read into `min_dunning_cents`), MRR and the CLI
  all work in cents. The CLI still takes and prints amounts in currency units.
- The ledger stores one signed integer per leg (debits positive, credits negative); an entry
  balances when its legs sum to zero, and `Ledger.balance` is debits minus credits. `ledger
  balances` now shows the side (Dr/Cr) of each balance.
- Invoices are booked line by line: each line credits its revenue account and its share of the
  invoice's tax (`Invoice.line_taxes`), so that a credit note can reverse exactly what its line
  booked.
- Data files: the format goes to 2. `Store.load` still reads format 1 files (dollar floats,
  debit/credit legs) and converts them on the fly; the next save writes format 2.

## Credit notes

- `paystream credit-note INVOICE AMOUNT --reason TEXT [--line N]` credits an amount (before tax)
  against one line of an open or paid invoice, plus the matching part of the tax booked on that
  line.
- The credit first lowers what the invoice still owes (an invoice credited down to zero is paid);
  the rest goes to the customer's account credit. A line can't be credited more than it was
  invoiced for, and credit notes and cash refunds together never give back more than the invoice
  total. Credited invoices can no longer be voided.
- Each credit note gets a number from its own yearly sequence (`CN-2024-000001`), is posted to
  the ledger (revenue and tax back, receivable or customer credit down) and is listed by
  `paystream credit-notes [--customer ID]`.

## Tests

Updated every test that used dollar floats, added tests for the format 1 upgrade, the signed
ledger, per-line tax booking and credit notes (library and CLI). `python3 -B -m unittest` is green.
