"""Workspace membership.

Membership is what every other kind of access is derived from (document grants
aside): API keys - and anything else a member issues on their own authority - act
through the issuing member's *current* role. That is why every membership change
invalidates the permission cache for the whole workspace, not just for the
member's own ``user:`` principal: cached resolutions of credentials they issued
must go too.
"""

from __future__ import annotations

from .errors import Conflict, NotFound, PermissionDenied
from .models import Member
from .normalize import normalize_user_id
from .permissions import authorize, user_principal
from .roles import RANK, Permission, Role, parse_role


class MemberOps:
    def add_member(self, principal: str, workspace_id: str, user_id: str, role: object) -> Member:
        uid = normalize_user_id(user_id)
        new_role = parse_role(role)
        with self.store.lock:
            actor_role = authorize(self, principal, Permission.MANAGE_MEMBERS, workspace_id=workspace_id)
            self.store.get_workspace(workspace_id)
            if RANK[new_role] > RANK[actor_role]:
                raise PermissionDenied(principal, "assign_" + new_role.value, workspace_id)
            if self.store.member(workspace_id, uid) is not None:
                raise Conflict(f"{uid} is already a member of {workspace_id}")
            member = Member(workspace_id, uid, new_role, self.clock.now())
            self.store.members[(workspace_id, uid)] = member
            self.cache.invalidate(workspace_id=workspace_id)
            self._audit(workspace_id, principal, "member.added", f"member:{uid}", role=new_role.value)
            return member

    def change_role(self, principal: str, workspace_id: str, user_id: str, role: object) -> Member:
        uid = normalize_user_id(user_id)
        new_role = parse_role(role)
        with self.store.lock:
            actor_role = authorize(self, principal, Permission.MANAGE_MEMBERS, workspace_id=workspace_id)
            member = self.store.member(workspace_id, uid)
            if member is None:
                raise NotFound("member", uid)
            if RANK[member.role] > RANK[actor_role] or RANK[new_role] > RANK[actor_role]:
                raise PermissionDenied(principal, "assign_" + new_role.value, workspace_id)
            if member.role is Role.OWNER and new_role is not Role.OWNER:
                self._ensure_other_owner(workspace_id, uid)
            old = member.role
            member.role = new_role
            self.cache.invalidate(workspace_id=workspace_id)
            self._audit(
                workspace_id, principal, "member.role_changed", f"member:{uid}", old=old.value, new=new_role.value
            )
            return member

    def remove_member(self, principal: str, workspace_id: str, user_id: str) -> None:
        uid = normalize_user_id(user_id)
        with self.store.lock:
            leaving_self = principal == user_principal(uid)
            if leaving_self:
                authorize(self, principal, Permission.READ, workspace_id=workspace_id)
                actor_role = None
            else:
                actor_role = authorize(self, principal, Permission.MANAGE_MEMBERS, workspace_id=workspace_id)
            member = self.store.member(workspace_id, uid)
            if member is None:
                raise NotFound("member", uid)
            if actor_role is not None and RANK[member.role] > RANK[actor_role]:
                raise PermissionDenied(principal, "remove_" + member.role.value, workspace_id)
            if member.role is Role.OWNER:
                self._ensure_other_owner(workspace_id, uid)
            del self.store.members[(workspace_id, uid)]
            for key in [k for k, g in self.store.grants.items() if g.workspace_id == workspace_id and g.user_id == uid]:
                del self.store.grants[key]
            self.cache.invalidate(workspace_id=workspace_id)
            self._audit(workspace_id, principal, "member.removed", f"member:{uid}")

    def list_members(self, principal: str, workspace_id: str) -> list[tuple[str, Role]]:
        with self.store.lock:
            authorize(self, principal, Permission.READ, workspace_id=workspace_id)
            return [(m.user_id, m.role) for m in self.store.members_of(workspace_id)]

    def _ensure_other_owner(self, workspace_id: str, uid: str) -> None:
        owners = [m for m in self.store.members_of(workspace_id) if m.role is Role.OWNER and m.user_id != uid]
        if not owners:
            raise Conflict("a workspace needs at least one owner")
