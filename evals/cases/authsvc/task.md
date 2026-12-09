# Token refactor: refresh rotation, revocation list, scopes, epoch expiry, session search

**Refresh token rotation.** `RefreshTokenStore.use` is replaced by `rotate(token, client_id)`. Every
exchange marks the presented token as rotated and returns a new refresh token in the same *token
family* (new table `token_families`, new module `families.py`). A token can be exchanged once;
presenting one that was already rotated revokes the whole family, its refresh tokens and the
sessions they produced (OAuth 2.0 Security BCP, refresh token reuse detection).
`AuthService.refresh` now returns a `Refreshed(session_token, session, refresh_token)` and
sessions created this way remember their family. Refresh tokens issued before this change have no
family; they are moved into a family of their own the first time they are used, so nobody has to
log in again because of the deploy.

**Revocation list.** `revocation.RevocationList` keeps the hash of token values that must not be
accepted any more, of any kind. Security can now revoke a leaked token from its value alone:
`authsvc revoke-value TOKEN` / `AdminService.revoke_token_value` (needs `tokens:revoke`, audited).
Every authentication path checks the list.

**Scopes.** API tokens and refresh tokens can be limited to scopes (`scopes.py`): permission names
or `resource:*`. A request needs the permission from the user's roles *and* from the credential's
scopes; `Authenticator.require` answers `InsufficientScope` otherwise. A token can never be given a
scope its user does not have. Sessions from a refresh token carry the token's scopes. Tokens
without scopes (all existing ones) keep working as before. CLI: `create-token --scope S`.

**API token format.** New API tokens look like `ak_<id>.<secret>`; the row stores the hash of the
secret and lookups go by id. Old `ak_<secret>` tokens are still accepted. `tokens.digest` is
renamed to `tokens.hash_token`.

**Expiry storage.** Schema version 5 rebuilds `sessions`, `api_tokens` and `refresh_tokens` with
`expires_at` as integer epoch seconds (`clock.to_epoch` / `clock.from_epoch`) and adds indexes on
it, so expiry checks compare and index numbers. Existing rows are converted by the migration.
Other timestamps stay ISO text.

**Session search for the admin console.** `AdminService.search_sessions(actor, **filters)` (needs
`sessions:read`) and `authsvc search-sessions`: filter by user, IP prefix, created since, family and
`active` (neither revoked nor expired); sort by `created`, `last_seen`, `expires`, `user` or `ip`
as `key:asc|desc`; paged like the other lists.

Tests: new suites for scopes, revocation, families and search; refresh tests rewritten for
rotation; a migration test upgrades a version 4 database with data.
