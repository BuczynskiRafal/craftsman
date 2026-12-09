# docvault

A small multi-tenant document store: workspaces with members and roles, documents with
revisions, tags, per-document sharing, search, attachments with export, an in-process cache and an
audit log. SQLite for data, the local file
system for attachment content. Python 3.10+, standard library only.

The HTTP front end lives in another repository; it turns each HTTP request into a request dict and
calls `App.handle` (see `docvault/app.py`).

```bash
python3 -m unittest            # run the tests
python3 -m docvault.maintenance config.json   # housekeeping, run nightly
```

See `CONTRIBUTING.md` for the conventions and `docs/access.md` for the access model.
