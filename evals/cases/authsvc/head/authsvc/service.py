"""The facade that wires the stores together; applications and the CLI only talk to this."""

from __future__ import annotations

from datetime import timedelta
from typing import Iterable, NamedTuple

from . import audit, hashing
from . import scopes as scopes_mod
from .apitokens import ApiToken, ApiTokenStore
from .audit import AuditLog
from .clock import Clock, SystemClock
from .config import Settings
from .db import Database
from .errors import InvalidCredentials, NotFound, PermissionDenied
from .families import TokenFamilyStore
from .login import LoginService
from .migrations import migrate
from .principal import Principal
from .ratelimit import RateLimiter
from .refresh import RefreshTokenStore
from .revocation import RevocationList
from .roles import DEFAULT_ROLE, RoleStore
from .scopes import Scopes
from .sessions import Session, SessionStore
from .tokens import mask
from .users import User, UserStore
from .validation import validate_password


class Refreshed(NamedTuple):
    """What a client gets for a refresh token: a new session and the next refresh token."""

    session_token: str
    session: Session
    refresh_token: str


class AuthService:
    def __init__(self, db: Database, settings: Settings | None = None, clock: Clock | None = None) -> None:
        self.db = db
        self.settings = settings or Settings()
        self.clock = clock or SystemClock()
        self.users = UserStore(db, self.clock)
        self.roles = RoleStore(db, self.clock)
        self.audit = AuditLog(db, self.clock)
        self.revocations = RevocationList(db, self.clock)
        self.families = TokenFamilyStore(db, self.clock)
        self.sessions = SessionStore(db, self.clock, self.settings, self.revocations)
        self.api_tokens = ApiTokenStore(db, self.clock, self.settings, self.revocations)
        self.refresh_tokens = RefreshTokenStore(db, self.clock, self.settings, self.families, self.revocations,
                                                self.audit)
        self.limiter = RateLimiter(db, self.clock)
        self.logins = LoginService(self.users, self.sessions, self.limiter, self.audit, self.settings)

    @classmethod
    def open(cls, path: str, settings: Settings | None = None, clock: Clock | None = None) -> "AuthService":
        db = Database(path)
        migrate(db, clock)
        return cls(db, settings, clock)

    # --- accounts -------------------------------------------------------------------------------

    def register(
        self, username: str, email: str, password: str, *, display_name: str = "", role: str = DEFAULT_ROLE,
        actor_id: int | None = None,
    ) -> User:
        validate_password(password, self.settings.password_min_length, username)
        encoded = hashing.hash_password(password, self.settings.hash_iterations)
        with self.db.transaction():
            user = self.users.create(username, email, encoded, display_name)
            self.roles.grant(user.id, role, granted_by=actor_id)
            self.audit.record(audit.USER_CREATED, actor_id=actor_id, subject_id=user.id, role=role)
        return user

    def change_password(self, user_id: int, old: str, new: str, *, keep_session: int | None = None) -> int:
        """Change the password and end every other session; returns how many were ended."""
        user = self.users.get(user_id)
        if not hashing.verify_password(old, user.password_hash):
            raise InvalidCredentials("current password is wrong")
        validate_password(new, self.settings.password_min_length, user.username)
        with self.db.transaction():
            self.users.set_password_hash(user_id, hashing.hash_password(new, self.settings.hash_iterations))
            ended = self.sessions.revoke_all_for_user(user_id, except_session=keep_session)
            self.refresh_tokens.revoke_all_for_user(user_id)
            self.audit.record(audit.PASSWORD_CHANGED, actor_id=user_id, subject_id=user_id, sessions_ended=ended)
        return ended

    # --- sessions -------------------------------------------------------------------------------

    def login(self, username: str, password: str, *, ip: str = "", user_agent: str = "") -> tuple[str, Session]:
        return self.logins.login(username, password, ip=ip, user_agent=user_agent)

    def logout(self, token: str) -> bool:
        try:
            session = self.sessions.authenticate(token)
        except Exception:
            return False
        self.sessions.revoke(session.id)
        self.audit.record(audit.LOGOUT, actor_id=session.user_id, subject_id=session.user_id, session_id=session.id)
        return True

    def authenticate_session(self, token: str) -> Session:
        session = self.sessions.authenticate(token)
        user = self.users.get(session.user_id)
        if user.disabled:
            self.sessions.revoke(session.id)
            raise InvalidCredentials("account is disabled")
        return self.sessions.touch(session)

    # --- API tokens -----------------------------------------------------------------------------

    def create_api_token(
        self, user_id: int, name: str, *, ttl: timedelta | None = None, scopes: Iterable[str] | None = None,
    ) -> tuple[str, ApiToken]:
        self.roles.require(user_id, "tokens:write")
        requested = scopes_mod.parse(scopes)
        scopes_mod.ensure_within(requested, self.roles.permissions_for(user_id))
        token, record = self.api_tokens.create(user_id, name, ttl=ttl, scopes=requested)
        self.audit.record(audit.TOKEN_CREATED, actor_id=user_id, subject_id=user_id, token_id=record.id,
                          scopes=scopes_mod.encode(requested))
        return token, record

    def revoke_api_token(self, actor_id: int, token_id: int) -> bool:
        record = self.api_tokens.get(token_id)
        if record.user_id != actor_id and not self.roles.has_permission(actor_id, "tokens:revoke"):
            raise PermissionDenied("cannot revoke another user's token")
        done = self.api_tokens.revoke(token_id)
        if done:
            self.audit.record(audit.TOKEN_REVOKED, actor_id=actor_id, subject_id=record.user_id, token_id=token_id)
        return done

    def revoke_token_value(self, actor_id: int, value: str, *, reason: str = "") -> bool:
        """Put a leaked token value on the revocation list, whatever kind of token it is."""
        self.require(actor_id, "tokens:revoke")
        done = self.revocations.revoke_value(value, revoked_by=actor_id, reason=reason)
        if done:
            self.audit.record(audit.TOKEN_VALUE_REVOKED, actor_id=actor_id, token=mask(value.strip()), reason=reason)
        return done

    def authenticate_api_token(self, token: str) -> ApiToken:
        record = self.api_tokens.authenticate(token)
        if self.users.get(record.user_id).disabled:
            raise InvalidCredentials("account is disabled")
        return record

    # --- refresh tokens -------------------------------------------------------------------------

    def issue_refresh_token(
        self, session_token: str, client_id: str, *, scopes: Iterable[str] | None = None,
    ) -> str:
        """A refresh token for the client of a logged in session, starting a new token family.

        The token gets the requested scopes, never more than the session itself has.
        """
        session = self.authenticate_session(session_token)
        requested = scopes_mod.narrower(scopes_mod.parse(scopes), session.scopes)
        scopes_mod.ensure_within(requested, self.roles.permissions_for(session.user_id))
        token, record = self.refresh_tokens.issue(session.user_id, client_id, scopes=requested)
        self.audit.record(audit.REFRESH_ISSUED, actor_id=session.user_id, subject_id=session.user_id,
                          client_id=record.client_id, refresh_id=record.id, family_id=record.family_id)
        return token

    def refresh(self, refresh_token: str, client_id: str, *, ip: str = "", user_agent: str = "") -> Refreshed:
        """Rotate a refresh token: a new session and the next refresh token of the same family."""
        new_refresh, record = self.refresh_tokens.rotate(refresh_token, client_id)
        if self.users.get(record.user_id).disabled:
            self.refresh_tokens.families.revoke(record.family_id, reason="disabled")
            raise InvalidCredentials("account is disabled")
        token, session = self.sessions.create(
            record.user_id, ip=ip, user_agent=user_agent, scopes=record.scopes, family_id=record.family_id,
        )
        self.sessions.enforce_limit(record.user_id)
        self.audit.record(audit.REFRESH_ROTATED, actor_id=record.user_id, subject_id=record.user_id,
                          refresh_id=record.id, parent_id=record.parent_id, session_id=session.id)
        return Refreshed(token, session, new_refresh)

    def revoke_family(self, actor_id: int, family_id: str) -> bool:
        family = self.families.get(family_id)
        if family.user_id != actor_id:
            self.require(actor_id, "sessions:revoke")
        done = self.families.revoke(family_id, reason="revoked")
        if done:
            self.audit.record(audit.FAMILY_REVOKED, actor_id=actor_id, subject_id=family.user_id, family_id=family_id)
        return done

    # --- principals -----------------------------------------------------------------------------

    def principal(self, user_id: int, via: str, credential_id: int, scopes: Scopes | None = None) -> Principal:
        user = self.users.get(user_id)
        return Principal(user.id, user.username, via, credential_id, self.roles.permissions_for(user.id), scopes)

    def require(self, user_id: int, permission: str) -> None:
        try:
            self.roles.require(user_id, permission)
        except NotFound:
            raise PermissionDenied(f"unknown user {user_id}") from None
