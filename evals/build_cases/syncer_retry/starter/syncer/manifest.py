"""Local manifest: what this machine last synced.

Maps remote path -> ``ManifestEntry(checksum, version, synced_at)``. Stored as JSON next to the
synced tree and written with ``atomic.atomic_write_text``. ``synced_at`` is an aware UTC ISO
timestamp from the injected clock.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .atomic import atomic_write_text
from .checksum import sha256_hex
from .operations import OpResult
from .paths import normalize_remote_path

FORMAT_VERSION = 1


@dataclass(frozen=True)
class ManifestEntry:
    checksum: str
    version: int
    synced_at: str


class Manifest:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else None
        self.entries: dict[str, ManifestEntry] = {}
        self._pending_data: dict[str, bytes] = {}

    def get(self, remote_path: str) -> ManifestEntry | None:
        return self.entries.get(normalize_remote_path(remote_path))

    def paths(self) -> list[str]:
        return sorted(self.entries)

    def remember_upload_data(self, remote_path: str, data: bytes) -> None:
        self._pending_data[normalize_remote_path(remote_path)] = data

    def apply(self, results: Iterable[OpResult], when: datetime) -> None:
        if when.tzinfo is None:
            raise ValueError("synced_at must be timezone-aware")
        stamp = when.isoformat()
        for res in results:
            if res.op == "upload" and res.version is not None:
                data = self._pending_data.pop(res.path, None)
                checksum = sha256_hex(data) if data is not None else ""
                self.entries[res.path] = ManifestEntry(checksum, res.version, stamp)
            elif res.op == "delete":
                self.entries.pop(res.path, None)
            elif res.op == "download" and res.data is not None:
                prev = self.entries.get(res.path)
                self.entries[res.path] = ManifestEntry(sha256_hex(res.data), prev.version if prev else 0, stamp)

    def to_json(self) -> str:
        body = {"format": FORMAT_VERSION, "entries": {k: asdict(v) for k, v in sorted(self.entries.items())}}
        return json.dumps(body, indent=2, sort_keys=True) + "\n"

    def save(self) -> None:
        if self.path is not None:
            atomic_write_text(self.path, self.to_json())

    @classmethod
    def load(cls, path: str | Path) -> "Manifest":
        m = cls(path)
        p = Path(path)
        if not p.exists():
            return m
        raw = json.loads(p.read_text(encoding="utf-8"))
        if raw.get("format") != FORMAT_VERSION:
            raise ValueError(f"unsupported manifest format {raw.get('format')!r}")
        for key, value in raw.get("entries", {}).items():
            m.entries[normalize_remote_path(key)] = ManifestEntry(**value)
        return m
