# docshare

Multi-tenant document service library: workspaces, members with roles, documents
with version history, comments, document-level grants, API keys, full-text search
and an append-only audit log.

```python
from docshare import DocService, FrozenClock

svc = DocService(clock=FrozenClock())
ws = svc.create_workspace("alice", "Acme")
doc = svc.create_document("user:alice", ws.workspace_id, "Plan", "draft")
svc.add_member("user:alice", ws.workspace_id, "bob", "viewer")
svc.get_document("user:bob", ws.workspace_id, doc.document_id).content  # "draft"
```

Run the tests with `python3 -m unittest` from the repository root.
See `docs/ARCHITECTURE.md` and `CONTRIBUTING.md` before adding a feature.
