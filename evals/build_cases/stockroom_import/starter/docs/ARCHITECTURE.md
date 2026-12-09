# Architecture

## Modules

| module         | role                                                        |
|----------------|-------------------------------------------------------------|
| `storage.py`   | JSON document, lock file, `atomic_write`, `transaction()`   |
| `models.py`    | `Item`, `Location`, `Movement`, `AuditEntry` dataclasses    |
| `sku.py`       | `normalize_sku`, the canonical form of item keys            |
| `money.py`     | integer cents, `parse_money` / `format_money`               |
| `clock.py`     | injectable clock, aware UTC timestamps                      |
| `inventory.py` | item mutators (register, receive, issue, count, ...)        |
| `locations.py` | storage locations                                           |
| `movements.py` | movement ledger helpers and reasons                         |
| `audit.py`     | audit trail                                                 |
| `search.py`    | `find` / `search`                                           |
| `lowstock.py`  | low-stock report                                            |
| `reports.py`   | valuation, ledger reconciliation                            |
| `weekly.py`    | weekly activity report (cron, Mondays)                      |
| `sync.py`      | webshop sales and supplier prices (cron, nightly)           |
| `export.py`    | CSV export                                                  |
| `repair.py`    | fix ledger drift                                            |
| `cli.py`       | argparse front end                                          |

## Concurrency and durability

Three processes write the same store file: people using the CLI, the nightly
`sync` cron job and the webshop hook (which calls `sync.apply_sales` for each
order). Hence:

* every writer holds the lock file `<store>.lock` for the whole
  read-modify-write (`Store.lock()` / `Store.transaction()`); without it two
  writers read the same document and the second commit silently drops the
  first one's changes;
* the document is replaced with `atomic_write` only, so readers (reports,
  search) never see a half-written file and a crash keeps the old document;
* one logical operation is one commit. Bulk operations (sync, repair) apply
  all their records in one transaction: if something fails half-way, nothing
  is written. Bad *records* are skipped and reported; they do not abort.

## Data model invariants

* Keys of `items` are `normalize_sku` output (see `sku.py`).
* `Item.quantity` is a cached total of the item's movements (see
  `movements.py`); `stockroom reconcile` reports drift.
* Every item's `location` is a key of `locations`.

## Time

`Store(path, clock=...)` takes a clock; `SystemClock` in production,
`FixedClock` in tests. See `clock.py`.
