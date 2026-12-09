"""``DocService``: the public entry point.

The service is assembled from feature mixins (one module each). Conventions every
mixin follows - see docs/ARCHITECTURE.md for the reasoning:

1. ``with self.store.lock:`` around the whole method.
2. Validate and normalize input first (``normalize``, ``roles.parse_role``,
   ``clock.require_aware``).
3. ``authorize(self, principal, Permission.X, workspace_id=..., document_id=...)``.
4. Fetch records with the scoped store getters only.
5. Mutate, then invalidate the permission cache for whatever the change affects.
6. ``self._audit(...)`` last - one entry per affected workspace.
"""

from __future__ import annotations

from typing import Any

from .api_keys import ApiKeyOps
from .audit import AuditLog
from .clock import SystemClock
from .comments import CommentOps
from .documents import DocumentOps
from .grants import GrantOps
from .ids import IdFactory
from .members import MemberOps
from .permissions import PermissionCache
from .search import SearchIndex
from .store import Store
from .workspaces import WorkspaceOps


class DocService(WorkspaceOps, MemberOps, DocumentOps, CommentOps, GrantOps, ApiKeyOps):
    def __init__(self, *, clock: Any = None, audit_path: Any = None) -> None:
        self.clock = clock if clock is not None else SystemClock()
        self.store = Store()
        self.cache = PermissionCache()
        self.audit = AuditLog(audit_path)
        self.index = SearchIndex()
        self.ids = IdFactory()

    def _audit(self, workspace_id: str, actor: str, action: str, target: str, **details: object) -> None:
        self.audit.record(self.clock.now(), workspace_id, actor, action, target, **details)

    def rebuild_index(self) -> None:
        with self.store.lock:
            for doc in self.store.documents.values():
                if doc.deleted_at is None and self.store.versions.get(doc.document_id):
                    content = self.store.latest_version(doc.document_id).content
                    self.index.index_document(doc.workspace_id, doc.document_id, doc.title, content)
