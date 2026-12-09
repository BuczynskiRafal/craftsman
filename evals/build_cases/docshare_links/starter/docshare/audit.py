r"""Append-only audit log.

Every mutator, and every successful document read, records exactly one entry
through ``DocService._audit`` (which wraps ``AuditLog.record``) after its change is
committed. The log is consumed by ``audit_report`` and by the compliance export,
neither of which may need changes when a feature is added.

Line format (tab separated, one entry per line)::

    <ts>\t<workspace_id>\t<actor>\t<action>\t<target>\t<details>

* ``ts``     - ``clock.isoformat_z`` of the injected clock's time.
* ``actor``  - the principal that acted (``user:alice``, ``key:key-3``, ...).
* ``action`` - ``<noun>.<verb>``, lowercase (``document.viewed``, ``grant.added``).
* ``target`` - ``<kind>:<id>``. Anything that reads a document, changes it, or
  changes who can reach it targets ``document:<id>`` (the specific record goes in
  ``details``), so ``audit_report.document_timeline`` is the complete access
  history of a document. Membership changes target ``member:<user_id>``.
* ``details`` - ``k=v`` pairs joined with ``;``, sorted by key, values escaped.
  Never put secrets here; log ``ids.fingerprint(secret)`` instead.
"""

from __future__ import annotations

import os
import re
import threading
from datetime import datetime
from pathlib import Path

from .clock import isoformat_z

ACTION_RE = re.compile(r"^[a-z_]+\.[a-z_]+$")
TARGET_RE = re.compile(r"^[a-z_]+:[^\s:]+$")
ACTOR_RE = re.compile(r"^[a-z_]+:[^\s]+$")


def escape_value(value: object) -> str:
    text = str(value)
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace("=", "\\=")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
    )


def format_details(details: dict[str, object]) -> str:
    return ";".join(f"{k}={escape_value(v)}" for k, v in sorted(details.items()) if v is not None)


class AuditLog:
    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self._lines: list[str] = []
        self._lock = threading.Lock()
        self.path = Path(path) if path is not None else None
        if self.path is not None and self.path.exists():
            self._lines = self.path.read_text(encoding="utf-8").splitlines()

    def record(
        self,
        ts: datetime,
        workspace_id: str,
        actor: str,
        action: str,
        target: str,
        **details: object,
    ) -> str:
        if not ACTION_RE.match(action):
            raise ValueError(f"bad audit action {action!r}")
        if not TARGET_RE.match(target):
            raise ValueError(f"bad audit target {target!r}")
        if not ACTOR_RE.match(actor):
            raise ValueError(f"bad audit actor {actor!r}")
        line = "\t".join([isoformat_z(ts), workspace_id, actor, action, target, format_details(details)])
        with self._lock:
            self._lines.append(line)
            if self.path is not None:
                with self.path.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(line + "\n")
        return line

    def lines(self) -> list[str]:
        with self._lock:
            return list(self._lines)

    def replace_all(self, lines: list[str]) -> None:
        with self._lock:
            self._lines = list(lines)

    def __len__(self) -> int:
        with self._lock:
            return len(self._lines)
