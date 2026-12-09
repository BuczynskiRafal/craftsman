"""Long-lived API tokens (``ak_<id>.<secret>``) for scripts and integrations.

A token belongs to a user and acts with that user's permissions, narrowed by its scopes when it
has any. ``list_tokens`` returns plain dicts (the stored row without the hash) because reports and
exports consume them directly.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from . import scopes as scopes_mod
from . import tokens
from .clock import Clock, from_epoch, from_iso, from_iso_or_none, to_epoch, to_iso
from .config import Settings
from .db import Database
from .errors import InvalidToken, NotFound, TokenExpired, TokenRevoked
from .revocation import RevocationList
from .scopes import Scopes
from .validation import clean_label

PUBLIC_COLUMNS = ("id", "user_id", "name", "created_at", "last_used_at", "expires_at", "revoked_at", "scopes")


@dataclass(frozen=True)
class ApiToken:
    id: int
    user_id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None
    scopes: Scopes | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "ApiToken":
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            name=row["name"],
            created_at=from_iso(row["created_at"]),
            last_used_at=from_iso_or_none(row["last_used_at"]),
            expires_at=from_epoch(row["expires_at"]),
            revoked_at=from_iso_or_none(row["revoked_at"]),
            scopes=scopes_mod.decode(row["scopes"]),
        )


class ApiTokenStore:
    def __init__(
        self, db: Database, clock: Clock, settings: Settings, revocations: RevocationList | None = None,
    ) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings
        self.revocations = revocations or RevocationList(db, clock)

    def create(
        self, user_id: int, name: str, *, ttl: timedelta | None = None, expires_at: datetime | None = None,
        scopes: Scopes | None = None,
    ) -> tuple[str, ApiToken]:
        now = self.clock.now()
        if expires_at is None:
            expires_at = now + (ttl if ttl is not None else self.settings.api_token_ttl)
        secret = tokens.new_secret()
        cursor = self.db.execute(
            "INSERT INTO api_tokens (user_id, name, token_hash, created_at, expires_at, scopes)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, clean_label(name), tokens.hash_token(secret), to_iso(now), to_epoch(expires_at),
             scopes_mod.encode(scopes)),
        )
        token_id = int(cursor.lastrowid)
        return tokens.format_api_token(token_id, secret), self.get(token_id)

    def get(self, token_id: int) -> ApiToken:
        row = self.db.query_one("SELECT * FROM api_tokens WHERE id = ?", (token_id,))
        if row is None:
            raise NotFound(f"no api token {token_id}")
        return ApiToken.from_row(row)

    def _find(self, token: str) -> tuple[sqlite3.Row | None, str]:
        """The row of ``token`` and the hash of what was presented."""
        token_id, secret = tokens.split_api_token(token)
        presented = tokens.hash_token(secret)
        if token_id is None:
            return self.db.query_one("SELECT * FROM api_tokens WHERE token_hash = ?", (presented,)), presented
        row = self.db.query_one("SELECT * FROM api_tokens WHERE id = ?", (token_id,))
        if row is None or not tokens.same(row["token_hash"], presented):
            return None, presented
        return row, presented

    def authenticate(self, token: str) -> ApiToken:
        """The live API token for ``token``; raises an InvalidToken subclass for anything else."""
        if tokens.kind_of(token) != "api_token":
            raise InvalidToken("not an API token")
        row, presented = self._find(token)
        if row is None:
            raise InvalidToken("unknown API token")
        found = ApiToken.from_row(row)
        now = self.clock.now()
        if found.revoked_at is not None or self.revocations.contains(presented):
            raise TokenRevoked("API token was revoked")
        if found.expires_at <= now:
            raise TokenExpired("API token expired")
        self.db.execute("UPDATE api_tokens SET last_used_at = ? WHERE id = ?", (to_iso(now), found.id))
        return found

    def revoke(self, token_id: int) -> bool:
        cursor = self.db.execute(
            "UPDATE api_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), token_id),
        )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: int) -> int:
        cursor = self.db.execute(
            "UPDATE api_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (to_iso(self.clock.now()), user_id),
        )
        return cursor.rowcount

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["expires_at"] = to_iso(from_epoch(row["expires_at"]))
        granted = scopes_mod.decode(row["scopes"])
        data["scopes"] = None if granted is None else list(granted)
        return data

    def list_tokens(self, user_id: int | None = None, include_revoked: bool = False) -> list[dict[str, Any]]:
        """Tokens as dicts with the columns of PUBLIC_COLUMNS; timestamps as ISO-8601 text."""
        clauses, params = [], []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(user_id)
        if not include_revoked:
            clauses.append("revoked_at IS NULL")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.query(f"SELECT {', '.join(PUBLIC_COLUMNS)} FROM api_tokens {where} ORDER BY id", params)
        return [self._public(row) for row in rows]
