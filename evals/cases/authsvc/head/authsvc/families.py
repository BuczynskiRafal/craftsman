"""Token families.

Every refresh token belongs to a family: the first token issued to a client after a login, and
every token that was obtained by rotating a member of the family. Revoking a family ends all of
its refresh tokens and the sessions they produced.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import tokens
from .clock import Clock, from_iso, from_iso_or_none, to_iso
from .db import Database
from .errors import NotFound


@dataclass(frozen=True)
class TokenFamily:
    id: str
    user_id: int
    client_id: str
    created_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None


class TokenFamilyStore:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def create(self, user_id: int, client_id: str) -> str:
        family_id = tokens.new_family_id()
        self.db.execute(
            "INSERT INTO token_families (id, user_id, client_id, created_at) VALUES (?, ?, ?, ?)",
            (family_id, user_id, client_id, to_iso(self.clock.now())),
        )
        return family_id

    def get(self, family_id: str) -> TokenFamily:
        row = self.db.query_one("SELECT * FROM token_families WHERE id = ?", (family_id,))
        if row is None:
            raise NotFound(f"no token family {family_id}")
        return TokenFamily(row["id"], row["user_id"], row["client_id"], from_iso(row["created_at"]),
                           from_iso_or_none(row["revoked_at"]), row["revoke_reason"])

    def is_revoked(self, family_id: str) -> bool:
        row = self.db.query_one("SELECT revoked_at FROM token_families WHERE id = ?", (family_id,))
        return row is None or row["revoked_at"] is not None

    def revoke(self, family_id: str, reason: str) -> bool:
        """Revoke the family, its refresh tokens and its sessions; False if it was revoked already."""
        now = to_iso(self.clock.now())
        with self.db.transaction():
            cursor = self.db.execute(
                "UPDATE token_families SET revoked_at = ?, revoke_reason = ? WHERE id = ? AND revoked_at IS NULL",
                (now, reason, family_id),
            )
            self.db.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
                (now, family_id),
            )
            self.db.execute(
                "UPDATE sessions SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
                (now, family_id),
            )
        return cursor.rowcount == 1

    def revoke_all_for_user(self, user_id: int, reason: str) -> int:
        """Revoke every live family of the user and its refresh tokens; returns how many families."""
        now = to_iso(self.clock.now())
        with self.db.transaction():
            cursor = self.db.execute(
                "UPDATE token_families SET revoked_at = ?, revoke_reason = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, reason, user_id),
            )
            self.db.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE revoked_at IS NULL"
                " AND family_id IN (SELECT id FROM token_families WHERE user_id = ?)",
                (now, user_id),
            )
        return cursor.rowcount

    def for_user(self, user_id: int) -> list[TokenFamily]:
        rows = self.db.query("SELECT id FROM token_families WHERE user_id = ? ORDER BY created_at, id", (user_id,))
        return [self.get(r["id"]) for r in rows]
