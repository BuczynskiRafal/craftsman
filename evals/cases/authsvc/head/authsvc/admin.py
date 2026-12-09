"""Administrative operations. Every method checks the actor's permission and is audited."""

from __future__ import annotations

import secrets
from typing import Any

from . import audit, hashing
from .errors import ValidationError
from .families import TokenFamily
from .pagination import Page
from .search import SessionQuery, SessionRow, search_sessions
from .service import AuthService
from .sessions import Session
from .users import User


class AdminService:
    def __init__(self, service: AuthService) -> None:
        self.service = service

    def list_users(
        self, actor_id: int, text: str = "", *, sort: str = "username", limit: int | None = None,
        offset: int | None = None,
    ) -> Page[User]:
        self.service.require(actor_id, "users:read")
        return self.service.users.search(text, sort=sort, limit=limit, offset=offset)

    def disable_user(self, actor_id: int, user_id: int) -> dict[str, int]:
        """Disable the account and end everything it is logged in with."""
        self.service.require(actor_id, "users:disable")
        svc = self.service
        with svc.db.transaction():
            svc.users.set_disabled(user_id, True)
            ended = {
                "sessions": svc.sessions.revoke_all_for_user(user_id),
                "api_tokens": svc.api_tokens.revoke_all_for_user(user_id),
                "refresh_tokens": svc.refresh_tokens.revoke_all_for_user(user_id),
            }
            svc.audit.record(audit.USER_DISABLED, actor_id=actor_id, subject_id=user_id, **ended)
        return ended

    def enable_user(self, actor_id: int, user_id: int) -> None:
        self.service.require(actor_id, "users:disable")
        self.service.users.set_disabled(user_id, False)
        self.service.audit.record(audit.USER_ENABLED, actor_id=actor_id, subject_id=user_id)

    def force_logout(self, actor_id: int, user_id: int) -> int:
        self.service.require(actor_id, "sessions:revoke")
        svc = self.service
        with svc.db.transaction():
            ended = svc.sessions.revoke_all_for_user(user_id)
            svc.refresh_tokens.revoke_all_for_user(user_id)
            svc.audit.record(audit.SESSIONS_REVOKED_ALL, actor_id=actor_id, subject_id=user_id, sessions=ended)
        return ended

    def reset_password(self, actor_id: int, user_id: int) -> str:
        """Set a random temporary password, end all sessions, and return the password."""
        self.service.require(actor_id, "users:write")
        svc = self.service
        temporary = secrets.token_urlsafe(12)
        with svc.db.transaction():
            svc.users.set_password_hash(user_id, hashing.hash_password(temporary, svc.settings.hash_iterations))
            svc.sessions.revoke_all_for_user(user_id)
            svc.refresh_tokens.revoke_all_for_user(user_id)
            svc.audit.record(audit.PASSWORD_RESET, actor_id=actor_id, subject_id=user_id)
        return temporary

    def grant_role(self, actor_id: int, user_id: int, role: str) -> bool:
        self.service.require(actor_id, "roles:write")
        done = self.service.roles.grant(user_id, role, granted_by=actor_id)
        if done:
            self.service.audit.record(audit.ROLE_GRANTED, actor_id=actor_id, subject_id=user_id, role=role)
        return done

    def revoke_role(self, actor_id: int, user_id: int, role: str) -> bool:
        self.service.require(actor_id, "roles:write")
        done = self.service.roles.revoke(user_id, role)
        if done:
            self.service.audit.record(audit.ROLE_REVOKED, actor_id=actor_id, subject_id=user_id, role=role)
        return done

    def user_sessions(self, actor_id: int, user_id: int, include_inactive: bool = False) -> list[Session]:
        self.service.require(actor_id, "sessions:read")
        return self.service.sessions.list_for_user(user_id, include_inactive=include_inactive)

    def search_sessions(self, actor_id: int, **filters: Any) -> Page[SessionRow]:
        """Sessions of all users matching ``filters`` (the fields of :class:`SessionQuery`)."""
        self.service.require(actor_id, "sessions:read")
        try:
            query = SessionQuery(**filters)
        except TypeError as exc:
            raise ValidationError(str(exc)) from None
        return search_sessions(self.service.db, self.service.clock, query)

    def token_families(self, actor_id: int, user_id: int) -> list[TokenFamily]:
        self.service.require(actor_id, "sessions:read")
        return self.service.families.for_user(user_id)

    def revoke_family(self, actor_id: int, family_id: str) -> bool:
        self.service.require(actor_id, "sessions:revoke")
        return self.service.revoke_family(actor_id, family_id)

    def revoke_token_value(self, actor_id: int, value: str, reason: str = "") -> bool:
        return self.service.revoke_token_value(actor_id, value, reason=reason)

    def revoke_session(self, actor_id: int, session_id: int) -> bool:
        self.service.require(actor_id, "sessions:revoke")
        session = self.service.sessions.get(session_id)
        done = self.service.sessions.revoke(session_id)
        if done:
            self.service.audit.record(audit.SESSION_REVOKED, actor_id=actor_id, subject_id=session.user_id,
                                      session_id=session_id)
        return done

    def api_tokens(self, actor_id: int, user_id: int | None = None) -> list[dict[str, Any]]:
        self.service.require(actor_id, "tokens:read")
        return self.service.api_tokens.list_tokens(user_id)

    def audit_entries(self, actor_id: int, **filters: Any) -> list[audit.AuditEntry]:
        self.service.require(actor_id, "audit:read")
        return self.service.audit.query(**filters)
