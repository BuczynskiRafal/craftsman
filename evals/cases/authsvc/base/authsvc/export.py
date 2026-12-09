"""Export of the audit log, the user list and the API tokens for compliance requests."""

from __future__ import annotations

import csv
import json
from typing import IO, Any, Iterable, Mapping

from .audit import AuditEntry
from .clock import to_iso
from .users import User

AUDIT_FIELDS = ("id", "at", "event", "actor_id", "subject_id", "ip", "detail")
USER_FIELDS = ("id", "username", "email", "display_name", "disabled", "created_at")
TOKEN_FIELDS = ("id", "user_id", "name", "created_at", "last_used_at", "expires_at", "revoked_at")


def audit_rows(entries: Iterable[AuditEntry]) -> Iterable[dict[str, object]]:
    for entry in entries:
        yield {
            "id": entry.id,
            "at": to_iso(entry.at),
            "event": entry.event,
            "actor_id": entry.actor_id if entry.actor_id is not None else "",
            "subject_id": entry.subject_id if entry.subject_id is not None else "",
            "ip": entry.ip,
            "detail": json.dumps(entry.detail, sort_keys=True),
        }


def write_audit_csv(entries: Iterable[AuditEntry], stream: IO[str]) -> int:
    writer = csv.DictWriter(stream, fieldnames=AUDIT_FIELDS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for row in audit_rows(entries):
        writer.writerow(row)
        count += 1
    return count


def write_audit_jsonl(entries: Iterable[AuditEntry], stream: IO[str]) -> int:
    count = 0
    for row in audit_rows(entries):
        stream.write(json.dumps(row, sort_keys=True) + "\n")
        count += 1
    return count


def write_users_csv(users: Iterable[User], stream: IO[str]) -> int:
    writer = csv.DictWriter(stream, fieldnames=USER_FIELDS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for user in users:
        writer.writerow({k: v for k, v in user.public().items() if k in USER_FIELDS})
        count += 1
    return count


def write_api_tokens_csv(tokens: Iterable[Mapping[str, Any]], stream: IO[str]) -> int:
    """API tokens as ``ApiTokenStore.list_tokens`` returns them; the rows hold no token values or hashes."""
    writer = csv.DictWriter(stream, fieldnames=TOKEN_FIELDS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for token in tokens:
        writer.writerow(token)
        count += 1
    return count
