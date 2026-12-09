# Contributing to docvault

## Layout

- `docvault/<thing>.py` — repositories and domain logic. They take a `sqlite3.Connection` (and a
  clock, cache or blob store when they need one) and return models from `docvault/models.py`.
- `docvault/handlers/` — request handlers. They authenticate, validate input, check access, call
  repositories and record audit entries. Repositories never authenticate or check access.
- `docvault/router.py` — the route table.

## Rules

1. **SQL.** Values always go through `?` placeholders. SQL text may only be assembled from
   constants in code: column lists, the whitelisted sort columns of `search.SORT_COLUMNS`,
   `db.placeholders(n)`. Nothing from a request is ever formatted into SQL.
2. **Validation.** Everything from a request goes through `docvault/validation.py` (or a whitelist
   of the module that uses it) before it reaches a repository.
3. **Access.** Handlers load documents with `common.load_document(app, user, id, level)`, which
   checks the effective level from `docvault/access.py`. A document the user cannot read is reported
   as *not found*, never as *forbidden*, so ids cannot be probed.
4. **Caching.** Cached values: effective permission levels (`access.permission_key`) and the popular
   tags. Whoever changes the data behind a cached value invalidates it in the same request:
   grants, revokes and visibility changes call `access.invalidate_document`; a change to every
   document of one user calls `access.invalidate_user`. A cache key contains every parameter the
   cached value depends on.
5. **Paths.** File system paths built from anything that is not a constant go through
   `storage.safe_join`. File names of uploads are cleaned by `validation.clean_filename`.
6. **Time.** Never call `time.time()` or `datetime.now()`; use the clock you were given.
7. **Transactions.** A read-modify-write (read a row, compute, write it back) runs inside
   `db.transaction(conn)`.
8. **Audit.** Every successful state change made by a handler is recorded with `audit.record`.
9. **Migrations.** Append a new entry to `schema.MIGRATIONS`; never edit a released one.

## Tests

`python3 -m unittest` from the repository root. Tests use `tests/support.py` to build an `App` with
a `FixedClock`, temporary directories and low password-hashing cost.
