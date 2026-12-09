"""Housekeeping, run daily from cron as ``authsvc purge``.

Deletes sessions and refresh tokens that ended (expired or revoked) more than ``grace`` ago, API
tokens revoked more than 30 days ago, stale rate-limit windows and audit entries older than
``Settings.audit_retention``. Records that are still live are never touched.
"""

from __future__ import annotations

from datetime import timedelta

from .clock import Clock, to_iso
from .config import Settings
from .db import Database

API_TOKEN_KEEP = timedelta(days=30)

# Ended more than the grace period ago. Compared as instants rather than as text, because rows
# written by the legacy portal import and by hand during incidents do not all use one format.
ENDED = "julianday(expires_at) < julianday(:cutoff) OR julianday(revoked_at) < julianday(:cutoff)"


def purge(db: Database, clock: Clock, settings: Settings, *, grace: timedelta = timedelta(days=1)) -> dict[str, int]:
    """Delete what has ended; returns the number of rows deleted per table."""
    now = clock.now()
    cutoff = to_iso(now - grace)
    counts: dict[str, int] = {}
    with db.transaction():
        counts["sessions"] = db.execute(f"DELETE FROM sessions WHERE {ENDED}", {"cutoff": cutoff}).rowcount
        counts["refresh_tokens"] = db.execute(f"DELETE FROM refresh_tokens WHERE {ENDED}", {"cutoff": cutoff}).rowcount
        counts["api_tokens"] = db.execute(
            "DELETE FROM api_tokens WHERE revoked_at < ?", (to_iso(now - API_TOKEN_KEEP),)
        ).rowcount
        counts["rate_limits"] = db.execute(
            "DELETE FROM rate_limits WHERE window_start < ?", (to_iso(now - settings.login_window),)
        ).rowcount
        counts["audit_log"] = db.execute(
            "DELETE FROM audit_log WHERE at < ?", (to_iso(now - settings.audit_retention),)
        ).rowcount
    return counts
