"""Refresh tokens (``rt_...``) for native and command line clients.

A client that logged in once keeps a refresh token and exchanges it for a new session when its
session has expired. A refresh token is bound to a ``client_id`` and lives ``Settings.refresh_ttl``.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import tokens
from .clock import Clock, from_iso, from_iso_or_none, to_iso
from .config import Settings
from .db import Database
from .errors import InvalidToken, TokenExpired, TokenRevoked
from .validation import normalize_client_id


@dataclass(frozen=True)
class RefreshToken:
    id: int
    user_id: int
    client_id: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "RefreshToken":
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            client_id=row["client_id"],
            created_at=from_iso(row["created_at"]),
            last_used_at=from_iso_or_none(row["last_used_at"]),
            expires_at=from_iso(row["expires_at"]),
            revoked_at=from_iso_or_none(row["revoked_at"]),
        )


class RefreshTokenStore:
    def __init__(self, db: Database, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings

    def issue(self, user_id: int, client_id: str) -> tuple[str, RefreshToken]:
        now = self.clock.now()
        token = tokens.generate(tokens.REFRESH)
        cursor = self.db.execute(
            "INSERT INTO refresh_tokens (user_id, client_id, token_hash, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, normalize_client_id(client_id), tokens.digest(token), to_iso(now),
             to_iso(now + self.settings.refresh_ttl)),
        )
        row = self.db.query_one("SELECT * FROM refresh_tokens WHERE id = ?", (cursor.lastrowid,))
        return token, RefreshToken.from_row(row)

    def use(self, token: str, client_id: str) -> RefreshToken:
        """Check ``token`` for ``client_id`` and record its use; raises InvalidToken subclasses."""
        if tokens.kind_of(token) != "refresh_token":
            raise InvalidToken("not a refresh token")
        row = self.db.query_one("SELECT * FROM refresh_tokens WHERE token_hash = ?", (tokens.digest(token),))
        if row is None:
            raise InvalidToken("unknown refresh token")
        found = RefreshToken.from_row(row)
        now = self.clock.now()
        if found.client_id != normalize_client_id(client_id):
            raise InvalidToken("refresh token belongs to another client")
        if found.revoked_at is not None:
            raise TokenRevoked("refresh token was revoked")
        if found.expires_at <= now:
            raise TokenExpired("refresh token expired")
        self.db.execute("UPDATE refresh_tokens SET last_used_at = ? WHERE id = ?", (to_iso(now), found.id))
        return found

    def revoke(self, token: str) -> bool:
        cursor = self.db.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), tokens.digest(token)),
        )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: int) -> int:
        cursor = self.db.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), user_id),
        )
        return cursor.rowcount

    def list_for_user(self, user_id: int) -> list[RefreshToken]:
        rows = self.db.query("SELECT * FROM refresh_tokens WHERE user_id = ? ORDER BY id", (user_id,))
        return [RefreshToken.from_row(r) for r in rows]
