"""Refresh tokens (``rt_...``) for native and command line clients, with rotation.

A client that logged in once keeps a refresh token and exchanges it for a new session when its
session has expired. Every exchange *rotates* the token: the presented token is marked as rotated
and the client gets a new one in the same family (see :mod:`authsvc.families`). A refresh token is
bound to a ``client_id``, lives ``Settings.refresh_ttl`` and can be exchanged once.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import audit
from . import scopes as scopes_mod
from . import tokens
from .audit import AuditLog
from .clock import Clock, from_epoch, from_iso, from_iso_or_none, to_epoch, to_iso
from .config import Settings
from .db import Database
from .errors import InvalidToken, NotFound, TokenExpired, TokenReuseDetected, TokenRevoked
from .families import TokenFamilyStore
from .revocation import RevocationList
from .scopes import Scopes
from .validation import normalize_client_id


@dataclass(frozen=True)
class RefreshToken:
    id: int
    user_id: int
    client_id: str
    token_hash: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None
    family_id: str | None = None
    parent_id: int | None = None
    rotated_at: datetime | None = None
    scopes: Scopes | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "RefreshToken":
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            client_id=row["client_id"],
            token_hash=row["token_hash"],
            created_at=from_iso(row["created_at"]),
            last_used_at=from_iso_or_none(row["last_used_at"]),
            expires_at=from_epoch(row["expires_at"]),
            revoked_at=from_iso_or_none(row["revoked_at"]),
            family_id=row["family_id"],
            parent_id=row["parent_id"],
            rotated_at=from_iso_or_none(row["rotated_at"]),
            scopes=scopes_mod.decode(row["scopes"]),
        )


class RefreshTokenStore:
    def __init__(
        self, db: Database, clock: Clock, settings: Settings, families: TokenFamilyStore | None = None,
        revocations: RevocationList | None = None, log: AuditLog | None = None,
    ) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings
        self.families = families or TokenFamilyStore(db, clock)
        self.revocations = revocations or RevocationList(db, clock)
        self.log = log or AuditLog(db, clock)

    def issue(
        self, user_id: int, client_id: str, *, scopes: Scopes | None = None, family_id: str | None = None,
        parent_id: int | None = None,
    ) -> tuple[str, RefreshToken]:
        """A new refresh token; without ``family_id`` it starts a family of its own."""
        now = self.clock.now()
        client = normalize_client_id(client_id)
        if family_id is None:
            family_id = self.families.create(user_id, client)
        token = tokens.generate(tokens.REFRESH)
        cursor = self.db.execute(
            "INSERT INTO refresh_tokens (user_id, client_id, token_hash, created_at, expires_at, family_id,"
            " parent_id, scopes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, client, tokens.hash_token(token), to_iso(now), to_epoch(now + self.settings.refresh_ttl),
             family_id, parent_id, scopes_mod.encode(scopes)),
        )
        return token, self.get(int(cursor.lastrowid))

    def get(self, refresh_id: int) -> RefreshToken:
        row = self.db.query_one("SELECT * FROM refresh_tokens WHERE id = ?", (refresh_id,))
        if row is None:
            raise NotFound(f"no refresh token {refresh_id}")
        return RefreshToken.from_row(row)

    def _lookup(self, token: str, client_id: str) -> RefreshToken:
        if tokens.kind_of(token) != "refresh_token":
            raise InvalidToken("not a refresh token")
        row = self.db.query_one("SELECT * FROM refresh_tokens WHERE token_hash = ?", (tokens.hash_token(token),))
        if row is None:
            raise InvalidToken("unknown refresh token")
        found = RefreshToken.from_row(row)
        if found.client_id != normalize_client_id(client_id):
            raise InvalidToken("refresh token belongs to another client")
        return found

    def _check_usable(self, found: RefreshToken, now: datetime) -> None:
        """Raise unless ``found`` may be exchanged now."""
        if found.revoked_at is not None or self.revocations.contains(found.token_hash):
            raise TokenRevoked("refresh token was revoked")
        if found.family_id is not None and self.families.is_revoked(found.family_id):
            raise TokenRevoked("refresh token family was revoked")
        if found.expires_at <= now:
            raise TokenExpired("refresh token expired")
        if found.rotated_at is not None:
            # The token was exchanged before. Either the client is replaying it or someone else
            # holds a copy; the server cannot tell which, so the whole family ends, including the
            # newest token the legitimate client holds (it logs in again).
            self.families.revoke(found.family_id, reason="reuse")
            self.log.record(audit.REFRESH_REUSED, subject_id=found.user_id, refresh_id=found.id,
                            family_id=found.family_id)
            raise TokenReuseDetected("refresh token was already used")

    def _adopt(self, found: RefreshToken) -> RefreshToken:
        """Move a token issued before families existed into a family of its own."""
        family_id = self.families.create(found.user_id, found.client_id)
        self.db.execute("UPDATE refresh_tokens SET family_id = ? WHERE id = ?", (family_id, found.id))
        return self.get(found.id)

    def rotate(self, token: str, client_id: str) -> tuple[str, RefreshToken]:
        """Exchange ``token`` for a new refresh token of the same family.

        Raises an InvalidToken subclass when the token is unknown, belongs to another client, is
        revoked or expired, and :class:`TokenReuseDetected` when it was already rotated.
        """
        now = self.clock.now()
        found = self._lookup(token, client_id)
        self._check_usable(found, now)
        if found.family_id is None:
            found = self._adopt(found)
        with self.db.transaction():
            new_token, child = self.issue(
                found.user_id, found.client_id, family_id=found.family_id, parent_id=found.id,
            )
            self.db.execute(
                "UPDATE refresh_tokens SET rotated_at = ?, last_used_at = ? WHERE id = ?",
                (to_iso(now), to_iso(now), found.id),
            )
        return new_token, child

    def revoke(self, token: str) -> bool:
        """Revoke a refresh token by value, and with it its family."""
        row = self.db.query_one(
            "SELECT id, family_id FROM refresh_tokens WHERE token_hash = ?", (tokens.hash_token(token),)
        )
        if row is None:
            return False
        if row["family_id"] is not None:
            return self.families.revoke(row["family_id"], reason="revoked")
        cursor = self.db.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), row["id"]),
        )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: int) -> int:
        """Revoke every refresh token family of the user, and with it their refresh tokens."""
        return self.families.revoke_all_for_user(user_id, reason="revoked")

    def list_for_user(self, user_id: int) -> list[RefreshToken]:
        rows = self.db.query("SELECT * FROM refresh_tokens WHERE user_id = ? ORDER BY id", (user_id,))
        return [RefreshToken.from_row(r) for r in rows]

    def family_members(self, family_id: str) -> list[RefreshToken]:
        rows = self.db.query("SELECT * FROM refresh_tokens WHERE family_id = ? ORDER BY id", (family_id,))
        return [RefreshToken.from_row(r) for r in rows]
