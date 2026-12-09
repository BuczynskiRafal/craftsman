# Architecture

`BillingService` (`billing/service.py`) is the only public entry point. It is composed of one
mixin per feature (`customers.py`, `invoices.py`, `payments.py`) over shared infrastructure:

| module | role |
| --- | --- |
| `store.py` | in-memory records, `store.lock`, snapshot/restore (`COLLECTIONS`) |
| `txn.py` | `@mutating`: lock + audit entry for every state-changing method |
| `ledger.py` | double-entry ledger, chart of accounts, invariants |
| `money.py` | integer cents, banker's rounding, `allocate` |
| `currency.py` | `normalize_currency`, `require_same` |
| `idempotency.py` | idempotency keys for money-moving calls |
| `normalize.py` | input normalisers |
| `clock.py` | injected clock, month bounds |
| `audit.py` | audit trail |
| `reports.py`, `statements.py`, `dunning.py`, `exports.py`, `receipts.py` | read-only consumers |

## Money

All amounts are `int` cents. The rounding rule is round-half-to-even on exact rationals
(`money.round_half_even`); tax is `percent_of(net, rate_bp)` per invoice line, fixed at issue
time.

Splitting an amount into parts is always done with `money.allocate` (largest remainder): the
parts add up exactly and none is more than a cent away from its exact share. When an amount
is taken out of the same parts in several pieces over time, each piece is allocated against
what is still outstanding per part, so the final piece leaves every part at exactly zero
(`receipts.payment_splits` splits payments over an invoice's net and tax parts this way for
the cash-basis VAT return).

## Ledger

See the docstring of `ledger.py` for the chart of accounts and invariants. In short: every
entry balances, entries are append-only, and corrections reverse the original accounts
(an invoice's revenue lives in `revenue:<product>` per line, its tax in
`tax_payable:<code>`). The revenue report and the tax filing are computed only from these
accounts, so anything that changes what a customer was charged for must move the same
revenue and tax accounts, never a catch-all account.

After an invoice is completely reversed, every account it touched must net to exactly zero
for that invoice: the tax filing is per tax code and the auditors reconcile per product.

## Invoices are documents

An issued invoice never changes: lines, prices, discounts and tax are frozen. The fields that
move after issue are `status` (`open` -> `paid`, or `void`), `amount_paid_cents` (sum of the
payments received) and the void fields. The consumers (`reports.py`, `statements.py`,
`dunning.py`) read invoice objects and their `InvoiceLine`s directly and whitelist the
statuses they understand.

`balance_due = total - amount_paid` is what the customer portal shows and what dunning chases.

## Concurrency and retries

The service is used from a threaded HTTP gateway. Every state-changing method runs under
`store.lock` via `@mutating`; read-only consumers take the lock while they iterate.

The payment gateway client retries money-moving calls with the same idempotency key, from
several workers at once when a call times out. See `idempotency.py` for the exact rules.

## Persistence

`BillingService.save(path)` writes `Store.snapshot()` atomically (`fsutil.atomic_write_text`);
`BillingService.load(path)` restores it. Only collections listed in `Store.COLLECTIONS` and
fields listed in each record's `to_dict`/`from_dict` survive.

## Past incidents

* **2029 tax filing off by cents.** A bulk-credit script computed the tax part of each credit
  with `round()` and gave the remainder to the last line; tax codes drifted by a few cents per
  month and the filing did not match the ledger. Fix: `money.allocate` everywhere.
* **Double charge on gateway retry.** Payments were not idempotent; a timeout retry charged a
  customer twice. Fix: `idempotency.py`.
* **Overpayment race.** Two concurrent payments both passed the "balance due" check. Fix: the
  lock in `@mutating` around check-and-write.
