"""Workspace audit log.

``<workspace>/.projkit/audit.jsonl`` gets one line per workspace-level action
(create, rename, delete, export, import, ...), appended in order. Each line is
``jsonio.dumps_compact`` of ``{"at", "action", "project_id", "details"}``.

Details are passed through ``redact.redact_settings`` before they are written:
the audit log is shipped to support on request, so it counts as "leaving the
machine". Never put file contents in details; paths and counts are fine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .clock import Clock, isoformat
from .jsonio import dumps_compact, loads
from .redact import redact_settings

ACTIONS = frozenset(
    {
        "project.create",
        "project.rename",
        "project.delete",
        "project.settings",
        "project.export",
        "project.import",
    }
)


class AuditLog:
    def __init__(self, path: Path | str, *, clock: Clock) -> None:
        self.path = Path(path)
        self.clock = clock

    def record(self, action: str, *, project_id: str | None = None, **details: Any) -> dict[str, Any]:
        if action not in ACTIONS:
            raise ValueError(f"unknown audit action: {action}")
        entry = {
            "at": isoformat(self.clock.now()),
            "action": action,
            "project_id": project_id,
            "details": redact_settings(details),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(dumps_compact(entry) + "\n")
        return entry

    def entries(self, *, action: str | None = None, project_id: str | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = loads(line, what="audit line")
            if action is not None and entry.get("action") != action:
                continue
            if project_id is not None and entry.get("project_id") != project_id:
                continue
            out.append(entry)
        return out
