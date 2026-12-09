"""Revocation list: token values that must no longer be accepted, whatever store they live in.

Security uses it for tokens reported as leaked (a token pasted into a ticket, found by secret
scanning in a repository). The value is all they have, so the list is keyed by the hash of the
value and every authentication path checks it in addition to the token's own ``revoked_at``.
"""

from __future__ import annotations

from typing import Any

from . import tokens
from .clock import Clock, to_iso
from .db import Database
from .errors import ValidationError


class RevocationList:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def revoke_value(self, value: str, *, revoked_by: int | None = None, reason: str = "") -> bool:
        """Put a raw token value on the list; False when it was already there."""
        token = value.strip()
        kind = tokens.kind_of(token)
        if kind is None:
            raise ValidationError("not an authsvc token (expected ses_, ak_ or rt_)")
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO revoked_tokens (token_hash, kind, revoked_at, revoked_by, reason)"
            " VALUES (?, ?, ?, ?, ?)",
            (tokens.hash_token(token), kind, to_iso(self.clock.now()), revoked_by, reason.strip()),
        )
        return cursor.rowcount == 1

    def contains(self, token_hash: str) -> bool:
        """Whether a token value whose :func:`tokens.hash_token` is ``token_hash`` was revoked."""
        return self.db.query_one("SELECT 1 FROM revoked_tokens WHERE token_hash = ?", (token_hash,)) is not None

    def entries(self, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if kind is None:
            rows = self.db.query("SELECT * FROM revoked_tokens ORDER BY revoked_at DESC LIMIT ?", (limit,))
        else:
            rows = self.db.query(
                "SELECT * FROM revoked_tokens WHERE kind = ? ORDER BY revoked_at DESC LIMIT ?", (kind, limit)
            )
        return [dict(row) for row in rows]

    def __len__(self) -> int:
        return int(self.db.scalar("SELECT count(*) FROM revoked_tokens"))
