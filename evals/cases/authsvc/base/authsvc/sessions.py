"""Browser sessions.

A session token (``ses_...``) is created at login and sent back by the browser on every request.
Sessions expire ``Settings.session_ttl`` after they were last used: :meth:`SessionStore.touch`
slides the expiry forward, at most once per ``session_touch_interval``.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import tokens
from .clock import Clock, from_iso, from_iso_or_none, to_iso
from .config import Settings
from .db import Database
from .errors import InvalidToken, NotFound, TokenExpired, TokenRevoked


@dataclass(frozen=True)
class Session:
    id: int
    user_id: int
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    ip: str
    user_agent: str
    revoked_at: datetime | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Session":
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            created_at=from_iso(row["created_at"]),
            last_seen_at=from_iso(row["last_seen_at"]),
            expires_at=from_iso(row["expires_at"]),
            ip=row["ip"],
            user_agent=row["user_agent"],
            revoked_at=from_iso_or_none(row["revoked_at"]),
        )

    def is_active(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now


class SessionStore:
    def __init__(self, db: Database, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings

    def create(
        self, user_id: int, *, ip: str = "", user_agent: str = "", expires_at: datetime | None = None,
    ) -> tuple[str, Session]:
        """Start a session; returns the raw token (shown once) and the stored session.

        ``expires_at`` overrides the configured lifetime; the importer uses it to keep the expiry
        a session had in the system it came from.
        """
        now = self.clock.now()
        token = tokens.generate(tokens.SESSION)
        expiry = expires_at if expires_at is not None else now + self.settings.session_ttl
        cursor = self.db.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at, expires_at, ip, user_agent)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tokens.digest(token), user_id, to_iso(now), to_iso(now), to_iso(expiry), ip, user_agent[:256]),
        )
        return token, self.get(int(cursor.lastrowid))

    def get(self, session_id: int) -> Session:
        row = self.db.query_one("SELECT * FROM sessions WHERE id = ?", (session_id,))
        if row is None:
            raise NotFound(f"no session {session_id}")
        return Session.from_row(row)

    def authenticate(self, token: str) -> Session:
        """The live session for ``token``; raises an InvalidToken subclass otherwise."""
        if tokens.kind_of(token) != "session":
            raise InvalidToken("not a session token")
        row = self.db.query_one("SELECT * FROM sessions WHERE token_hash = ?", (tokens.digest(token),))
        if row is None:
            raise InvalidToken("unknown session")
        session = Session.from_row(row)
        if session.revoked_at is not None:
            raise TokenRevoked("session was revoked")
        if session.expires_at <= self.clock.now():
            raise TokenExpired("session expired")
        return session

    def touch(self, session: Session) -> Session:
        """Record use of the session and slide its expiry, unless it was touched very recently."""
        now = self.clock.now()
        if now - session.last_seen_at < self.settings.session_touch_interval:
            return session
        self.db.execute(
            "UPDATE sessions SET last_seen_at = ?, expires_at = ? WHERE id = ? AND revoked_at IS NULL",
            (to_iso(now), to_iso(now + self.settings.session_ttl), session.id),
        )
        return self.get(session.id)

    def revoke(self, session_id: int) -> bool:
        cursor = self.db.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), session_id),
        )
        return cursor.rowcount == 1

    def revoke_token(self, token: str) -> bool:
        cursor = self.db.execute(
            "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), tokens.digest(token)),
        )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: int, except_session: int | None = None) -> int:
        """Revoke every live session of the user (but ``except_session``); return how many."""
        cursor = self.db.execute(
            "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL AND id IS NOT ?",
            (to_iso(self.clock.now()), user_id, except_session),
        )
        return cursor.rowcount

    def list_for_user(self, user_id: int, include_inactive: bool = False) -> list[Session]:
        rows = self.db.query(
            "SELECT * FROM sessions WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,)
        )
        sessions = [Session.from_row(r) for r in rows]
        if include_inactive:
            return sessions
        now = self.clock.now()
        return [s for s in sessions if s.is_active(now)]

    def enforce_limit(self, user_id: int) -> int:
        """Revoke the oldest live sessions beyond ``max_sessions_per_user``; return how many."""
        now = to_iso(self.clock.now())
        with self.db.transaction():
            rows = self.db.query(
                "SELECT id FROM sessions WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ?"
                " ORDER BY last_seen_at DESC, id DESC",
                (user_id, now),
            )
            surplus = [r["id"] for r in rows[self.settings.max_sessions_per_user:]]
            for session_id in surplus:
                self.db.execute("UPDATE sessions SET revoked_at = ? WHERE id = ?", (now, session_id))
        return len(surplus)
