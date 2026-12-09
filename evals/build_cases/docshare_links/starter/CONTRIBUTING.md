# Contributing

## Ground rules

- Python 3.10+, standard library only.
- `python3 -m unittest` must stay green; add tests next to the feature
  (`tests/test_<feature>.py`).
- Public API lives on `DocService`. New features are a mixin module in
  `docshare/` added to `DocService`'s bases.

## Checklist for every new service method

1. Normalize/validate input first with the existing helpers (`normalize`,
   `roles`, `clock`). Bad input is `ValidationError`, never a crash.
2. Take `store.lock` for the whole method.
3. Call `permissions.authorize(...)` with the permission that matches the action
   (see the permission meanings in `docshare/roles.py`), passing `document_id=`
   when a document is involved.
4. Read records through the scoped store getters (`get_workspace`,
   `get_document`). Unknown, trashed, archived and other-tenant records all
   surface as `NotFound`.
5. After mutating, invalidate the permission cache for everything whose access
   may have changed (`cache.invalidate(...)`). New kinds of principal follow the
   resolver contract in `docshare/permissions.py`.
6. Write exactly one audit entry per affected workspace with `self._audit(...)`
   using the target conventions in `docshare/audit.py`. Never log secrets.
7. Time only comes from `self.clock`; see `docshare/clock.py` for deadlines.
8. New stored state follows the snapshot contract in `docshare/store.py`.

## Review focus

Reviewers look hardest at tenant scoping, cache invalidation and the audit trail;
those are the three things that have caused incidents (see ARCHITECTURE.md,
"Past incidents").
