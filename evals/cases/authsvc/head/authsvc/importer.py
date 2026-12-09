"""One-off import of live sessions from the legacy portal.

The portal exports its sessions as CSV with the columns ``legacy_id``, ``username``, ``expires``,
``ip`` and ``user_agent``. ``expires`` is ``YYYY-MM-DD HH:MM:SS`` in UTC, as the portal stored it.
Each imported session keeps its expiry, so nobody is logged out or kept logged in longer by the
switch. The new session tokens are returned per ``legacy_id`` so the portal can swap its cookies.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from typing import IO, Iterable, Mapping

from .clock import ensure_utc
from .service import AuthService

LEGACY_TIME = "%Y-%m-%d %H:%M:%S"
COLUMNS = ("legacy_id", "username", "expires", "ip", "user_agent")


@dataclass
class ImportResult:
    tokens: dict[str, str] = field(default_factory=dict)
    expired: list[str] = field(default_factory=list)
    unknown_users: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def import_sessions(service: AuthService, rows: Iterable[Mapping[str, str]]) -> ImportResult:
    result = ImportResult()
    now = service.clock.now()
    for number, row in enumerate(rows, start=2):
        legacy_id = (row.get("legacy_id") or "").strip()
        try:
            expires = datetime.strptime((row.get("expires") or "").strip(), LEGACY_TIME)
        except ValueError:
            result.errors.append(f"line {number}: bad expires {row.get('expires')!r}")
            continue
        if not legacy_id:
            result.errors.append(f"line {number}: no legacy_id")
            continue
        if ensure_utc(expires) <= now:
            result.expired.append(legacy_id)
            continue
        user = service.users.find_by_username(row.get("username") or "")
        if user is None or user.disabled:
            result.unknown_users.append(legacy_id)
            continue
        token, _ = service.sessions.create(
            user.id, ip=(row.get("ip") or "").strip(), user_agent=(row.get("user_agent") or "").strip(),
            expires_at=expires,
        )
        result.tokens[legacy_id] = token
    return result


def import_csv(service: AuthService, stream: IO[str]) -> ImportResult:
    reader = csv.DictReader(stream)
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        result = ImportResult()
        result.errors.append(f"missing columns: {', '.join(missing)}")
        return result
    return import_sessions(service, reader)
