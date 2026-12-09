# Contributing

## Ground rules

- Python 3.10+, standard library only.
- `python3 -m unittest` must stay green; add tests next to the feature
  (`tests/test_<feature>.py`). Use `tests/support.py` for fixtures and a `FrozenClock`.
- Public API lives on `BillingService`. A new feature is a mixin module in `billing/` added
  to `BillingService`'s bases; export new public types from `billing/__init__.py`.

## Checklist for a new state-changing method

1. Decorate it with `@mutating(subject=...)` (`billing/txn.py`). That gives you `store.lock`
   for the whole call and the audit entry. Do not lock or audit by hand.
2. Normalise input first (`normalize.py`, `currency.normalize_currency` /
   `currency.require_same`, `money.require_positive_cents`). Bad input is `ValidationError`;
   a currency that differs from the invoice's is `CurrencyMismatch`.
3. Money-moving calls take an `idempotency_key` and follow `idempotency.py` exactly like
   `record_payment` does (scope per customer, fingerprint of the normalised request, lookup
   before state checks, remember after success).
4. Amounts are int cents; splits use `money.allocate`; rounding uses `money.round_half_even`.
5. Post to the ledger through `Ledger.post`, using the accounts in the chart. Never edit an
   invoice's lines after issue; never introduce a new invoice status without updating
   `reports.py`, `statements.py` and `dunning.py`.
6. Time only comes from `self.clock`.
7. New collections go into `Store.COLLECTIONS` with `to_dict`/`from_dict`, so they survive
   `save`/`load`.

## Review focus

Reviewers look hardest at money splits, idempotency and anything the month-end close reads
(ledger accounts, invoice figures). Those caused the incidents listed in ARCHITECTURE.md.
