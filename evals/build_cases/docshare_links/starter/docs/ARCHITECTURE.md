# Architecture

```
DocService (service.py)
  = WorkspaceOps + MemberOps + DocumentOps + CommentOps + GrantOps + ApiKeyOps
      |            uses
      v
  permissions.authorize ---> PermissionCache ---> RESOLVERS[kind](...)
  store.Store (scoped getters, one RLock)
  audit.AuditLog  ---> audit_report (timeline, readers_of, actor_summary)
  search.SearchIndex (cache of titles + current content)
  storage (JSON snapshots via fsutil.atomic_write_text)
  clock (injected; aware UTC only)
```

## Tenancy

A workspace is the tenant boundary. Every record carries `workspace_id` and every
lookup is made *together with* the workspace the caller acts in. An id, token or
credential that was issued in workspace A must never resolve in workspace B -
including after `move_document` re-homes a document (its id is stable, so any
lookup that only uses the document id will happily follow it into the other
tenant). Anything issued for a document in the source workspace is dropped when
the document moves, for good: moving the document back does not revive it.

## Principals and authorization

Callers act as principals (`user:<id>`, `key:<id>`). `authorize()` resolves the
principal's role for (workspace, document) through `RESOLVERS` and checks the
role's permissions (`roles.ROLE_PERMISSIONS`). Delegated credentials (API keys
today) are re-resolved through the member who issued them on every check and are
capped with `lower_role`, so removing or demoting a member immediately removes or
narrows everything they handed out.

Resolutions are cached in `PermissionCache` keyed by
`(principal, workspace_id, document_id)`. The cache has no TTL of its own; it is
correct only because mutators invalidate it and resolvers report `valid_until`
for expiring credentials.

## Errors

See `docshare/errors.py`. Stale ids, trashed documents and dead credentials are
`NotFound`, never `KeyError`/`AttributeError`.

## Audit

One entry per change (and per document read), written last, in the line format
documented in `docshare/audit.py`. `audit_report.document_timeline()` is what
compliance exports per document; it only sees entries whose target is
`document:<id>`.

## Time

`DocService.clock` is injected (`FrozenClock` in tests). All datetimes are aware
UTC; API inputs go through `clock.require_aware`. Expiry checks use
`clock.is_expired` (the deadline itself is already expired).

## Past incidents

- *API key revocation lag* (fixed): `revoke_api_key` did not invalidate the
  cache, so a revoked key kept working until the process restarted.
- *Moved document leak* (fixed): grants survived `move_document` and gave access
  in the destination workspace.
- *Expired keys honoured for minutes* (fixed): the key resolver did not report
  `valid_until`, so a cached resolution outlived the key.
