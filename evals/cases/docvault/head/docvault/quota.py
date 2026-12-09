"""Per-user storage quota for attachments."""

from __future__ import annotations

import sqlite3

from . import attachments
from .errors import QuotaExceeded


def check_user_quota(conn: sqlite3.Connection, user, incoming_bytes: int, limit_bytes: int | None) -> int:
    """Raise QuotaExceeded if ``incoming_bytes`` more would put the user over the limit.

    Returns the bytes the user has stored so far. ``limit_bytes`` None means no limit.
    """
    used = attachments.total_bytes(conn, user.id)
    if limit_bytes is not None and used + incoming_bytes > limit_bytes:
        raise QuotaExceeded(
            f"storage quota of {limit_bytes} bytes exceeded",
            used=used,
            limit=limit_bytes,
            incoming=incoming_bytes,
        )
    return used


def usage(conn: sqlite3.Connection, user, limit_bytes: int | None) -> dict:
    """Used, limit and remaining bytes of a user, for display."""
    used = attachments.total_bytes(conn, user.id)
    remaining = None if limit_bytes is None else max(limit_bytes - used, 0)
    return {"used": used, "limit": limit_bytes, "remaining": remaining}
