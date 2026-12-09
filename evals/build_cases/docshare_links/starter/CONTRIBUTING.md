# Contributing

## Ground rules

- Python 3.10+, standard library only.
- `python3 -m unittest` must stay green; add tests next to the feature
  (`tests/test_<feature>.py`).
- Public API lives on `DocService`. New features are a mixin module in
  `docshare/` added to `DocService`'s bases.

## Checklist for every new service method

1. Normalize/validate input first (`normalize`, `roles.parse_role`,
   `clock.require_aware`). Bad input is `ValidationError`, never a crash.
2. Take `store.lock` for the whole method.
3. Call `permissions.authorize(...)` with the narrowest permission that matches
   the action, passing `document_id=` when a document is involved. Giving anyone
   else access to a document is `Permission.SHARE`.
4. Read records through the scoped store getters (`get_workspace`,
   `get_document`). Unknown, trashed, archived and other-tenant records all
   surface as `NotFound`.
5. After mutating, invalidate the permission cache for everything whose access
   may have changed (`cache.invalidate(principal=..., workspace_id=...,
   document_id=...)`). If you add a new kind of principal, add a resolver to
   `permissions.RESOLVERS`; it must report `valid_until` for anything that
   expires, and delegated credentials must be re-resolved through their issuer.
6. Write exactly one audit entry per affected workspace with `self._audit(...)`
   using the target conventions in `docshare/audit.py`. Never log secrets.
7. Time only comes from `self.clock`. Deadlines are checked with
   `clock.is_expired`.
8. If you add a collection to `Store`, register it in `Store.COLLECTIONS` so
   snapshots keep it, and give the record `to_dict`/`from_dict`.

## Review focus

Reviewers look hardest at tenant scoping, cache invalidation and the audit trail;
those are the three things that have caused incidents (see ARCHITECTURE.md,
"Past incidents").
