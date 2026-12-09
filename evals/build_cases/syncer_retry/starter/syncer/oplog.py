"""Operation log.

The oplog is the client's record of what it did; ``metrics.summarize``, ``report`` and the
``syncer log``/``syncer summary`` CLI commands read it, and support asks users to send the JSONL
file when a sync misbehaves.

Invariants (``metrics``/``report`` depend on them):

* exactly one ``OpRecord`` per logical operation of a sync, written when the operation is
  finished (succeeded or given up on), never one per request sent;
* ``attempts`` is how many times the request was sent for that operation (``>= 1``);
* ``status`` is ``"ok"`` or ``"error"``; on error ``error_code`` is ``errors.error_code(exc)`` of
  the error that ended the operation;
* ``duration_ms`` is measured with the injected clock and covers the whole operation;
* ``seq`` numbers the operations of one sync from 1, in submission order.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Iterator

from .atomic import atomic_write_text

STATUSES = ("ok", "error")


@dataclass(frozen=True)
class OpRecord:
    sync_id: str
    seq: int
    op: str
    path: str
    status: str
    attempts: int
    duration_ms: int
    bytes_up: int = 0
    bytes_down: int = 0
    error_code: str | None = None
    at: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"bad status {self.status!r}")
        if self.attempts < 1:
            raise ValueError("attempts must be >= 1")
        if self.status == "error" and not self.error_code:
            raise ValueError("error records need an error_code")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "OpRecord":
        return cls(**data)  # type: ignore[arg-type]


class OpLog:
    def __init__(self, records: Iterable[OpRecord] = ()) -> None:
        self._records: list[OpRecord] = list(records)

    def record(self, rec: OpRecord) -> None:
        self._records.append(rec)

    @property
    def records(self) -> list[OpRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterator[OpRecord]:
        return iter(list(self._records))

    def for_sync(self, sync_id: str) -> list[OpRecord]:
        return [r for r in self._records if r.sync_id == sync_id]

    def sync_ids(self) -> list[str]:
        seen: list[str] = []
        for r in self._records:
            if r.sync_id not in seen:
                seen.append(r.sync_id)
        return seen

    def to_jsonl(self) -> str:
        return "".join(json.dumps(r.to_dict(), sort_keys=True) + "\n" for r in self._records)

    def save(self, path: str | Path) -> None:
        atomic_write_text(path, self.to_jsonl())

    @classmethod
    def load(cls, path: str | Path) -> "OpLog":
        p = Path(path)
        if not p.exists():
            return cls()
        records = []
        for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                records.append(OpRecord.from_dict(json.loads(line)))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{p}:{lineno}: bad oplog record: {exc}") from exc
        return cls(records)
