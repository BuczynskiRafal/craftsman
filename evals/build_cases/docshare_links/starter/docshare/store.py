"""In-memory state of one docshare deployment.

Rules for code that touches the store:

* Hold ``store.lock`` for the whole read-check-write sequence of a mutator.
* Tenant scoping: a record is only ever looked up together with the workspace the
  caller is acting in. Use the scoped getters (``get_workspace``,
  ``get_document``) - they raise ``NotFound`` for ids that are unknown, archived,
  soft-deleted or that live in a *different* workspace. Raw dict access
  (``store.documents[...]``) is reserved for the store itself, ``storage`` and the
  permission resolvers, which do their own scoping.
* Every collection that must survive a restart is listed in ``COLLECTIONS`` and
  its record class provides ``to_dict`` / ``from_dict``; ``storage.save_snapshot``
  / ``load_snapshot`` iterate over it.
"""

from __future__ import annotations

import threading

from .errors import NotFound
from .models import ApiKey, Comment, Document, DocumentGrant, Member, Version, Workspace


class Store:
    # (attribute name, record class, key function) for snapshotting.
    COLLECTIONS = (
        ("workspaces", Workspace, lambda r: r.workspace_id),
        ("members", Member, lambda r: (r.workspace_id, r.user_id)),
        ("documents", Document, lambda r: r.document_id),
        ("comments", Comment, lambda r: r.comment_id),
        ("grants", DocumentGrant, lambda r: (r.document_id, r.user_id)),
        ("api_keys", ApiKey, lambda r: r.key_id),
    )

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.workspaces: dict[str, Workspace] = {}
        self.members: dict[tuple[str, str], Member] = {}
        self.documents: dict[str, Document] = {}
        self.versions: dict[str, list[Version]] = {}
        self.comments: dict[str, Comment] = {}
        self.grants: dict[tuple[str, str], DocumentGrant] = {}
        self.api_keys: dict[str, ApiKey] = {}

    # -- scoped getters -------------------------------------------------
    def get_workspace(self, workspace_id: str, *, include_archived: bool = False) -> Workspace:
        ws = self.workspaces.get(workspace_id)
        if ws is None or (ws.archived_at is not None and not include_archived):
            raise NotFound("workspace", workspace_id)
        return ws

    def get_document(self, workspace_id: str, document_id: str, *, include_deleted: bool = False) -> Document:
        self.get_workspace(workspace_id)
        doc = self.documents.get(document_id)
        if doc is None or doc.workspace_id != workspace_id:
            raise NotFound("document", document_id)
        if doc.deleted_at is not None and not include_deleted:
            raise NotFound("document", document_id)
        return doc

    def documents_in(self, workspace_id: str, *, include_deleted: bool = False) -> list[Document]:
        self.get_workspace(workspace_id)
        docs = [d for d in self.documents.values() if d.workspace_id == workspace_id]
        if not include_deleted:
            docs = [d for d in docs if d.deleted_at is None]
        return sorted(docs, key=lambda d: d.document_id)

    def member(self, workspace_id: str, user_id: str) -> Member | None:
        return self.members.get((workspace_id, user_id))

    def members_of(self, workspace_id: str) -> list[Member]:
        return sorted((m for m in self.members.values() if m.workspace_id == workspace_id), key=lambda m: m.user_id)

    def grant(self, document_id: str, user_id: str) -> DocumentGrant | None:
        return self.grants.get((document_id, user_id))

    def grants_for(self, document_id: str) -> list[DocumentGrant]:
        return sorted((g for g in self.grants.values() if g.document_id == document_id), key=lambda g: g.user_id)

    def latest_version(self, document_id: str) -> Version:
        history = self.versions.get(document_id)
        if not history:
            raise NotFound("version", document_id)
        return history[-1]

    def comments_on(self, document_id: str) -> list[Comment]:
        return sorted(
            (c for c in self.comments.values() if c.document_id == document_id and c.deleted_at is None),
            key=lambda c: (c.created_at, c.comment_id),
        )
