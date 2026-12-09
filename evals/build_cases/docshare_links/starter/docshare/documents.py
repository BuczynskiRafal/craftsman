"""Documents and their version history.

Deletion is two-stage: ``delete_document`` moves a document to the trash
(``deleted_at`` set; it is ``NotFound`` everywhere except the trash APIs) and
``purge_document`` removes it and everything hanging off it for good.

``move_document`` re-homes a document into another workspace. The document id
stays the same, but access that was issued in the source workspace for it (today:
document grants) is dropped: an id or credential from workspace A must never
resolve in workspace B.
"""

from __future__ import annotations

from .errors import Conflict, NotFound
from .models import Document, DocumentView, Version, VersionInfo
from .normalize import normalize_content, normalize_title
from .permissions import authorize, can
from .roles import Permission


class DocumentOps:
    # -- helpers ----------------------------------------------------------
    def _view(self, doc: Document) -> DocumentView:
        latest = self.store.latest_version(doc.document_id)
        return DocumentView(
            doc.workspace_id, doc.document_id, doc.title, latest.number, latest.content, doc.updated_at, doc.restricted
        )

    def _append_version(self, doc: Document, content: str, author: str) -> Version:
        now = self.clock.now()
        version = Version(doc.document_id, doc.current_version + 1, content, author, now)
        self.store.versions.setdefault(doc.document_id, []).append(version)
        doc.current_version = version.number
        doc.updated_at = now
        return version

    # -- API ----------------------------------------------------------------
    def create_document(
        self, principal: str, workspace_id: str, title: str, content: str = "", *, restricted: bool = False
    ) -> DocumentView:
        clean_title = normalize_title(title)
        body = normalize_content(content)
        with self.store.lock:
            authorize(self, principal, Permission.EDIT, workspace_id=workspace_id)
            self.store.get_workspace(workspace_id)
            now = self.clock.now()
            doc = Document(self.ids.next("doc"), workspace_id, clean_title, principal, now, now, bool(restricted))
            self.store.documents[doc.document_id] = doc
            self._append_version(doc, body, principal)
            if restricted:
                # The creator must keep access to a restricted document.
                kind, _, ident = principal.partition(":")
                if kind == "user":
                    self._put_grant(workspace_id, doc.document_id, ident, "editor", principal)
            self.index.index_document(workspace_id, doc.document_id, doc.title, body)
            self._audit(workspace_id, principal, "document.created", f"document:{doc.document_id}", title=clean_title)
            return self._view(doc)

    def get_document(self, principal: str, workspace_id: str, document_id: str) -> DocumentView:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id)
            view = self._view(doc)
            self._audit(workspace_id, principal, "document.viewed", f"document:{document_id}", version=view.version)
            return view

    def update_document(
        self,
        principal: str,
        workspace_id: str,
        document_id: str,
        content: str,
        *,
        expected_version: int | None = None,
    ) -> DocumentView:
        body = normalize_content(content)
        with self.store.lock:
            authorize(self, principal, Permission.EDIT, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id)
            if expected_version is not None and expected_version != doc.current_version:
                raise Conflict(f"{document_id} is at version {doc.current_version}, not {expected_version}")
            version = self._append_version(doc, body, principal)
            self.index.index_document(workspace_id, document_id, doc.title, body)
            self._audit(workspace_id, principal, "document.updated", f"document:{document_id}", version=version.number)
            return self._view(doc)

    def rename_document(self, principal: str, workspace_id: str, document_id: str, title: str) -> DocumentView:
        clean_title = normalize_title(title)
        with self.store.lock:
            authorize(self, principal, Permission.EDIT, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id)
            doc.title = clean_title
            doc.updated_at = self.clock.now()
            self.index.index_document(workspace_id, document_id, clean_title, self.store.latest_version(document_id).content)
            self._audit(workspace_id, principal, "document.renamed", f"document:{document_id}", title=clean_title)
            return self._view(doc)

    def set_restricted(self, principal: str, workspace_id: str, document_id: str, restricted: bool) -> DocumentView:
        with self.store.lock:
            authorize(self, principal, Permission.SHARE, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id)
            doc.restricted = bool(restricted)
            self.cache.invalidate(document_id=document_id)
            self._audit(workspace_id, principal, "document.restricted", f"document:{document_id}", value=doc.restricted)
            return self._view(doc)

    def list_documents(self, principal: str, workspace_id: str) -> list[DocumentView]:
        with self.store.lock:
            docs = self.store.documents_in(workspace_id)
            return [
                self._view(d)
                for d in docs
                if can(self, principal, Permission.READ, workspace_id=workspace_id, document_id=d.document_id)
            ]

    def search(self, principal: str, workspace_id: str, query: str, limit: int = 20) -> list[DocumentView]:
        with self.store.lock:
            self.store.get_workspace(workspace_id)
            hits = []
            for doc_id in self.index.search(workspace_id, query, limit=limit * 2):
                if not can(self, principal, Permission.READ, workspace_id=workspace_id, document_id=doc_id):
                    continue
                try:
                    hits.append(self._view(self.store.get_document(workspace_id, doc_id)))
                except NotFound:
                    continue
            return hits[:limit]

    def history(self, principal: str, workspace_id: str, document_id: str) -> list[VersionInfo]:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            return [
                VersionInfo(v.number, v.author, v.created_at, len(v.content))
                for v in self.store.versions.get(document_id, [])
            ]

    def get_version(self, principal: str, workspace_id: str, document_id: str, number: int) -> str:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            for version in self.store.versions.get(document_id, []):
                if version.number == number:
                    return version.content
            raise NotFound("version", f"{document_id}@{number}")

    def delete_document(self, principal: str, workspace_id: str, document_id: str) -> None:
        with self.store.lock:
            authorize(self, principal, Permission.DELETE, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id)
            doc.deleted_at = self.clock.now()
            self.index.remove_document(document_id)
            self.cache.invalidate(document_id=document_id)
            self._audit(workspace_id, principal, "document.deleted", f"document:{document_id}")

    def restore_document(self, principal: str, workspace_id: str, document_id: str) -> DocumentView:
        with self.store.lock:
            authorize(self, principal, Permission.DELETE, workspace_id=workspace_id, document_id=document_id)
            doc = self.store.get_document(workspace_id, document_id, include_deleted=True)
            if doc.deleted_at is None:
                raise Conflict(f"{document_id} is not in the trash")
            doc.deleted_at = None
            self.index.index_document(workspace_id, document_id, doc.title, self.store.latest_version(document_id).content)
            self.cache.invalidate(document_id=document_id)
            self._audit(workspace_id, principal, "document.restored", f"document:{document_id}")
            return self._view(doc)

    def trash(self, principal: str, workspace_id: str) -> list[str]:
        with self.store.lock:
            authorize(self, principal, Permission.DELETE, workspace_id=workspace_id)
            return [d.document_id for d in self.store.documents_in(workspace_id, include_deleted=True) if d.deleted_at]

    def purge_document(self, principal: str, workspace_id: str, document_id: str) -> None:
        with self.store.lock:
            authorize(self, principal, Permission.MANAGE_WORKSPACE, workspace_id=workspace_id)
            self.store.get_document(workspace_id, document_id, include_deleted=True)
            self._forget_document(document_id)
            self._audit(workspace_id, principal, "document.purged", f"document:{document_id}")

    def move_document(self, principal: str, workspace_id: str, document_id: str, target_workspace_id: str) -> DocumentView:
        with self.store.lock:
            authorize(self, principal, Permission.DELETE, workspace_id=workspace_id, document_id=document_id)
            authorize(self, principal, Permission.EDIT, workspace_id=target_workspace_id)
            doc = self.store.get_document(workspace_id, document_id)
            self.store.get_workspace(target_workspace_id)
            if target_workspace_id == workspace_id:
                raise Conflict("document is already in that workspace")
            # Access issued in the source workspace does not travel, and it is not
            # suspended either: it is dropped, so moving the document back later
            # does not bring it back.
            for key in [k for k, g in self.store.grants.items() if g.document_id == document_id]:
                del self.store.grants[key]
            doc.workspace_id = target_workspace_id
            for comment in self.store.comments.values():
                if comment.document_id == document_id:
                    comment.workspace_id = target_workspace_id
            self.index.remove_document(document_id)
            self.index.index_document(target_workspace_id, document_id, doc.title, self.store.latest_version(document_id).content)
            self.cache.invalidate(document_id=document_id)
            self._audit(workspace_id, principal, "document.moved_out", f"document:{document_id}", to=target_workspace_id)
            self._audit(
                target_workspace_id, principal, "document.moved_in", f"document:{document_id}", source=workspace_id
            )
            return self._view(doc)

    def _forget_document(self, document_id: str) -> None:
        """Remove a document and every record that hangs off it."""
        self.store.documents.pop(document_id, None)
        self.store.versions.pop(document_id, None)
        for key in [k for k, c in self.store.comments.items() if c.document_id == document_id]:
            del self.store.comments[key]
        for key in [k for k, g in self.store.grants.items() if g.document_id == document_id]:
            del self.store.grants[key]
        self.index.remove_document(document_id)
        self.cache.invalidate(document_id=document_id)
