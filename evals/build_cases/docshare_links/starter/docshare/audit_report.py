"""Read-side of the audit log: parsing and the reports compliance asks for.

This module only knows the line format documented in ``audit``; it must keep
working unchanged as features are added. ``parse_line`` is strict on purpose: a
malformed line raises ``AuditFormatError`` instead of being skipped silently.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from .clock import parse_iso_z


class AuditFormatError(ValueError):
    pass


@dataclass(frozen=True)
class AuditEntry:
    ts: datetime
    workspace_id: str
    actor: str
    action: str
    target: str
    details: dict[str, str] = field(default_factory=dict)

    @property
    def target_kind(self) -> str:
        return self.target.split(":", 1)[0]

    @property
    def target_id(self) -> str:
        return self.target.split(":", 1)[1]


def _split_unescaped(text: str, sep: str) -> list[str]:
    parts, buf, i = [], [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            buf.append(text[i : i + 2])
            i += 2
            continue
        if ch == sep:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _unescape(text: str) -> str:
    out, i = [], 0
    mapping = {"t": "\t", "n": "\n"}
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            out.append(mapping.get(text[i + 1], text[i + 1]))
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def parse_details(text: str) -> dict[str, str]:
    if not text:
        return {}
    result: dict[str, str] = {}
    for pair in _split_unescaped(text, ";"):
        pieces = _split_unescaped(pair, "=")
        if len(pieces) != 2 or not pieces[0]:
            raise AuditFormatError(f"bad details pair {pair!r}")
        result[_unescape(pieces[0])] = _unescape(pieces[1])
    return result


def parse_line(line: str) -> AuditEntry:
    cols = line.rstrip("\n").split("\t")
    if len(cols) != 6:
        raise AuditFormatError(f"expected 6 columns, got {len(cols)}: {line!r}")
    ts_text, workspace_id, actor, action, target, details = cols
    try:
        ts = parse_iso_z(ts_text)
    except ValueError as exc:
        raise AuditFormatError(str(exc)) from None
    if "." not in action or ":" not in target or ":" not in actor:
        raise AuditFormatError(f"malformed action/target/actor: {line!r}")
    return AuditEntry(ts, workspace_id, actor, action, target, parse_details(details))


def parse_lines(lines: Iterable[str]) -> list[AuditEntry]:
    return [parse_line(line) for line in lines if line.strip()]


def document_timeline(lines: Iterable[str], workspace_id: str, document_id: str) -> list[AuditEntry]:
    """Everything that happened to, or through, one document, oldest first."""
    target = f"document:{document_id}"
    entries = [e for e in parse_lines(lines) if e.workspace_id == workspace_id and e.target == target]
    return sorted(entries, key=lambda e: e.ts)


def readers_of(lines: Iterable[str], workspace_id: str, document_id: str) -> list[str]:
    """Distinct actors that viewed the document."""
    seen: dict[str, None] = {}
    for entry in document_timeline(lines, workspace_id, document_id):
        if entry.action == "document.viewed":
            seen.setdefault(entry.actor, None)
    return list(seen)


def actor_summary(lines: Iterable[str], workspace_id: str) -> dict[str, dict[str, int]]:
    summary: dict[str, Counter[str]] = defaultdict(Counter)
    for entry in parse_lines(lines):
        if entry.workspace_id == workspace_id:
            summary[entry.actor][entry.action] += 1
    return {actor: dict(counts) for actor, counts in sorted(summary.items())}


def daily_counts(lines: Iterable[str], workspace_id: str) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for entry in parse_lines(lines):
        if entry.workspace_id == workspace_id:
            counts[entry.ts.date().isoformat()] += 1
    return dict(sorted(counts.items()))


def render_timeline(entries: Iterable[AuditEntry]) -> str:
    rows = []
    for e in entries:
        extra = ", ".join(f"{k}={v}" for k, v in sorted(e.details.items()))
        rows.append(f"{e.ts.isoformat()}  {e.actor:<20} {e.action:<22} {extra}".rstrip())
    return "\n".join(rows)
