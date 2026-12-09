"""Document-level grants: give one user a role on one document, independent of
(or on top of) workspace membership. Grants are capped by the granter's own role
and require SHARE on the document."""

from __future__ import annotations

from .errors import NotFound, PermissionDenied
from .models import DocumentGrant
from .normalize import normalize_user_id
from .permissions import authorize
from .roles import GRANTABLE_DOCUMENT_ROLES, Permission, at_most, parse_role


class GrantOps:
    def _put_grant(self, workspace_id: str, document_id: str, user_id: str, role: object, granted_by: str) -> DocumentGrant:
        grant = DocumentGrant(
            workspace_id, document_id, user_id, parse_role(role), granted_by, self.clock.now()
        )
        self.store.grants[(document_id, user_id)] = grant
        self.cache.invalidate(document_id=document_id)
        return grant

    def grant_document_access(
        self, principal: str, workspace_id: str, document_id: str, user_id: str, role: object
    ) -> DocumentGrant:
        uid = normalize_user_id(user_id)
        grant_role = parse_role(role, allowed=GRANTABLE_DOCUMENT_ROLES)
        with self.store.lock:
            actor_role = authorize(self, principal, Permission.SHARE, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            if not at_most(grant_role, actor_role):
                raise PermissionDenied(principal, "grant_" + grant_role.value, workspace_id, document_id)
            grant = self._put_grant(workspace_id, document_id, uid, grant_role, principal)
            self._audit(
                workspace_id, principal, "grant.added", f"document:{document_id}", user=uid, role=grant_role.value
            )
            return grant

    def revoke_document_access(self, principal: str, workspace_id: str, document_id: str, user_id: str) -> None:
        uid = normalize_user_id(user_id)
        with self.store.lock:
            authorize(self, principal, Permission.SHARE, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id, include_deleted=True)
            grant = self.store.grant(document_id, uid)
            if grant is None or grant.workspace_id != workspace_id:
                raise NotFound("grant", f"{document_id}/{uid}")
            del self.store.grants[(document_id, uid)]
            self.cache.invalidate(document_id=document_id)
            self._audit(workspace_id, principal, "grant.revoked", f"document:{document_id}", user=uid)

    def list_grants(self, principal: str, workspace_id: str, document_id: str) -> list[DocumentGrant]:
        with self.store.lock:
            authorize(self, principal, Permission.SHARE, workspace_id=workspace_id, document_id=document_id)
            self.store.get_document(workspace_id, document_id)
            return self.store.grants_for(document_id)
