"""Password login.

Attempts are rate limited per client IP and per user name. An unknown user name costs the same
time as a wrong password (``hashing.dummy_verify``) and produces the same error, so the response
does not tell whether an account exists.
"""

from __future__ import annotations

from . import audit, hashing
from .audit import AuditLog
from .config import Settings
from .errors import AccountDisabled, InvalidCredentials, RateLimited
from .ratelimit import RateLimiter
from .sessions import Session, SessionStore
from .users import UserStore


class LoginService:
    def __init__(
        self, users: UserStore, sessions: SessionStore, limiter: RateLimiter, log: AuditLog, settings: Settings,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.limiter = limiter
        self.log = log
        self.settings = settings

    def _limit(self, username: str, ip: str) -> None:
        for key in (f"login:ip:{ip or '-'}", f"login:user:{username}"):
            try:
                self.limiter.hit(key, self.settings.login_attempts, self.settings.login_window)
            except RateLimited:
                self.log.record(audit.LOGIN_RATE_LIMITED, ip=ip, username=username, key=key)
                raise

    def login(self, username: str, password: str, *, ip: str = "", user_agent: str = "") -> tuple[str, Session]:
        name = username.strip().lower()
        self._limit(name, ip)
        user = self.users.find_by_username(name)
        if user is None:
            hashing.dummy_verify(password, self.settings.hash_iterations)
            self.log.record(audit.LOGIN_FAILED, ip=ip, username=name, reason="unknown user")
            raise InvalidCredentials("wrong user name or password")
        if not hashing.verify_password(password, user.password_hash):
            self.log.record(audit.LOGIN_FAILED, subject_id=user.id, ip=ip, username=name, reason="bad password")
            raise InvalidCredentials("wrong user name or password")
        if user.disabled:
            self.log.record(audit.LOGIN_FAILED, subject_id=user.id, ip=ip, username=name, reason="disabled")
            raise AccountDisabled("account is disabled")
        if hashing.needs_rehash(user.password_hash, self.settings.hash_iterations):
            self.users.set_password_hash(
                user.id, hashing.hash_password(password, self.settings.hash_iterations), changed=False
            )
            self.log.record(audit.PASSWORD_REHASHED, subject_id=user.id)
        self.limiter.reset(f"login:user:{name}")
        token, session = self.sessions.create(user.id, ip=ip, user_agent=user_agent)
        self.sessions.enforce_limit(user.id)
        self.log.record(audit.LOGIN_OK, actor_id=user.id, subject_id=user.id, ip=ip, session_id=session.id)
        return token, session
