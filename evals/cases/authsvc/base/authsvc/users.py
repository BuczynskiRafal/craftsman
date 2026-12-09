"""User accounts."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import pagination, sqlutil
from .clock import Clock, from_iso, to_iso
from .db import Database
from .errors import Conflict, NotFound
from .validation import normalize_email, normalize_username


@dataclass(frozen=True)
class User:
    id: int
    username: str
    email: str
    display_name: str
    password_hash: str
    disabled: bool
    created_at: datetime
    password_changed_at: datetime

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "User":
        return cls(
            id=row["id"],
            username=row["username"],
            email=row["email"],
            display_name=row["display_name"],
            password_hash=row["password_hash"],
            disabled=bool(row["disabled"]),
            created_at=from_iso(row["created_at"]),
            password_changed_at=from_iso(row["password_changed_at"]),
        )

    def public(self) -> dict[str, object]:
        """The fields that may be shown to an administrator (no password hash)."""
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "display_name": self.display_name,
            "disabled": self.disabled,
            "created_at": to_iso(self.created_at),
        }


USER_SORTS = {"username": "username", "created": "created_at", "id": "id"}


class UserStore:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def create(self, username: str, email: str, password_hash: str, display_name: str = "") -> User:
        name = normalize_username(username)
        address = normalize_email(email)
        now = to_iso(self.clock.now())
        try:
            cursor = self.db.execute(
                "INSERT INTO users (username, email, display_name, password_hash, created_at, password_changed_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (name, address, display_name.strip(), password_hash, now, now),
            )
        except sqlite3.IntegrityError as exc:
            raise Conflict(f"user name or e-mail already taken: {name}") from exc
        return self.get(int(cursor.lastrowid))

    def get(self, user_id: int) -> User:
        row = self.db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if row is None:
            raise NotFound(f"no user {user_id}")
        return User.from_row(row)

    def find_by_username(self, username: str) -> User | None:
        row = self.db.query_one("SELECT * FROM users WHERE username = ?", (username.strip().lower(),))
        return None if row is None else User.from_row(row)

    def find_by_email(self, email: str) -> User | None:
        row = self.db.query_one("SELECT * FROM users WHERE email = ?", (normalize_email(email),))
        return None if row is None else User.from_row(row)

    def set_password_hash(self, user_id: int, password_hash: str, changed: bool = True) -> None:
        """Store a new hash; ``changed=False`` for a rehash of the same password on login."""
        if changed:
            sql = "UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?"
            params: tuple[object, ...] = (password_hash, to_iso(self.clock.now()), user_id)
        else:
            sql = "UPDATE users SET password_hash = ? WHERE id = ?"
            params = (password_hash, user_id)
        if self.db.execute(sql, params).rowcount == 0:
            raise NotFound(f"no user {user_id}")

    def set_disabled(self, user_id: int, disabled: bool) -> None:
        cursor = self.db.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(disabled), user_id))
        if cursor.rowcount == 0:
            raise NotFound(f"no user {user_id}")

    def search(
        self, text: str = "", *, include_disabled: bool = True, sort: str = "username",
        limit: int | None = None, offset: int | None = None,
    ) -> pagination.Page[User]:
        limit, offset = pagination.clamp(limit, offset)
        clauses, params = [], []
        if text:
            clauses.append("(username LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\')")
            pattern = "%" + sqlutil.escape_like(text.strip().lower()) + "%"
            params += [pattern, pattern]
        if not include_disabled:
            clauses.append("disabled = 0")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        total = self.db.scalar(f"SELECT count(*) FROM users {where}", params)
        order = sqlutil.order_by(sort, USER_SORTS, "username")
        rows = self.db.query(f"SELECT * FROM users {where} {order} LIMIT ? OFFSET ?", [*params, limit, offset])
        return pagination.Page([User.from_row(r) for r in rows], int(total), limit, offset)
