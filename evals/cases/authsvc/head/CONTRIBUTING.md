# Contributing to authsvc

authsvc is the authentication library behind the customer portal and the internal tools. It is
used by several processes at once (web workers, cron jobs, the admin CLI) that share one sqlite
file. These conventions are what keeps that safe; reviews check them.

## Time

- Never call `datetime.now()`; take a `clock.Clock` in the constructor. Tests use `FixedClock`.
- Stored timestamps are ISO-8601 strings in UTC with an explicit `+00:00`, written by
  `clock.to_iso` and read by `clock.from_iso`.
- Expiry columns (`expires_at` of sessions, API tokens and refresh tokens) are integer seconds
  since the Unix epoch, written by `clock.to_epoch` and read by `clock.from_epoch`, so that the
  database can compare and index them as numbers (schema version 5).
- A naive datetime that comes from outside (CSV imports, CLI arguments, legacy data) is UTC.
  `clock.ensure_utc`, `to_iso` and `parse_user_time` already treat it that way; do not call
  `.timestamp()` or `.astimezone()` on a datetime whose origin you do not know.

## Tokens

- Raw token values (`ses_`, `ak_`, `rt_`) are returned to the client once and never stored or
  logged. The database holds `tokens.hash_token(value)`; every lookup goes through the hash. API
  tokens (`ak_<id>.<secret>`) store the hash of the secret and are looked up by id.
- Use `tokens.mask` when a token has to appear in a message.
- Every authentication path checks the revocation list (`revocation.RevocationList`) as well as
  the record's own `revoked_at`.
- Refresh tokens rotate: each one can be exchanged once, for a new one in the same family. A
  token presented a second time ends its whole family (`families.TokenFamilyStore.revoke`).
- Scopes (`scopes.py`) only ever narrow what the user's roles allow. `None` means unrestricted.

## Database

- Values are always bound (`?`). Identifiers and sort orders come only from allow-lists in code;
  `sqlutil.order_by` is the helper for user-chosen sorting.
- Anything that reads rows and writes based on what it read runs in `db.transaction()`
  (`BEGIN IMMEDIATE`). Single statements do not need one.
- Schema changes are new entries in `schema.MIGRATIONS`; shipped migrations are never edited.

## Errors and audit

- Authentication failures raise subclasses of `errors.AuthError`; edge code (`middleware`, `cli`)
  catches `AuthError` only. Missing records raise `errors.NotFound`.
- Every administrative action checks a permission (`roles`) and writes an audit entry.

## Tests

`python3 -m unittest` from the repository root. Tests build an in-memory service with
`tests.helpers.make_service()`, which uses a `FixedClock` and few hash iterations.
