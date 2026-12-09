"""Workspace lifecycle. A workspace is the tenant boundary."""

from __future__ import annotations

from .models import Member, Workspace
from .normalize import normalize_title, normalize_user_id, slugify
from .permissions import authorize, user_principal
from .roles import Permission, Role


class WorkspaceOps:
    def create_workspace(self, owner_user_id: str, name: str) -> Workspace:
        """Bootstrap a workspace; ``owner_user_id`` becomes its first owner."""
        user_id = normalize_user_id(owner_user_id)
        title = normalize_title(name)
        with self.store.lock:
            now = self.clock.now()
            ws = Workspace(self.ids.next("ws"), title, slugify(title), now)
            self.store.workspaces[ws.workspace_id] = ws
            self.store.members[(ws.workspace_id, user_id)] = Member(ws.workspace_id, user_id, Role.OWNER, now)
            self._audit(ws.workspace_id, user_principal(user_id), "workspace.created", f"workspace:{ws.workspace_id}")
            return ws

    def get_workspace(self, principal: str, workspace_id: str) -> Workspace:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id)
            return self.store.get_workspace(workspace_id)

    def rename_workspace(self, principal: str, workspace_id: str, name: str) -> Workspace:
        title = normalize_title(name)
        with self.store.lock:
            authorize(self, principal, Permission.MANAGE_WORKSPACE, workspace_id=workspace_id)
            ws = self.store.get_workspace(workspace_id)
            ws.name = title
            ws.slug = slugify(title)
            self._audit(workspace_id, principal, "workspace.renamed", f"workspace:{workspace_id}", name=title)
            return ws

    def archive_workspace(self, principal: str, workspace_id: str) -> None:
        with self.store.lock:
            authorize(self, principal, Permission.MANAGE_WORKSPACE, workspace_id=workspace_id)
            ws = self.store.get_workspace(workspace_id)
            for doc in self.store.documents_in(workspace_id, include_deleted=True):
                self.index.remove_document(doc.document_id)
            ws.archived_at = self.clock.now()
            self.cache.invalidate(workspace_id=workspace_id)
            self._audit(workspace_id, principal, "workspace.archived", f"workspace:{workspace_id}")
