"""Read-only view of a local directory to be synced.

Files are addressed by their remote path (``/`` + the path relative to the root, normalized).
Symlinks and anything resolving outside the root are skipped, so a push can never read files
outside the tree the user chose.
"""

from __future__ import annotations

import os
from pathlib import Path

from .paths import normalize_remote_path

IGNORED_NAMES = {".DS_Store", "Thumbs.db"}
IGNORED_SUFFIXES = (".tmp", ".part", "~")


class LocalTree:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(str(root))

    def _ignored(self, name: str) -> bool:
        return name in IGNORED_NAMES or name.endswith(IGNORED_SUFFIXES) or name.startswith(".syncer")

    def iter_paths(self) -> list[str]:
        found = []
        for dirpath, dirnames, filenames in os.walk(self.root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for name in sorted(filenames):
                full = Path(dirpath) / name
                if self._ignored(name) or full.is_symlink():
                    continue
                if not full.resolve().is_relative_to(self.root):
                    continue
                rel = full.relative_to(self.root).as_posix()
                found.append(normalize_remote_path(rel))
        return sorted(found)

    def read(self, remote_path: str) -> bytes:
        rel = normalize_remote_path(remote_path).lstrip("/")
        full = (self.root / rel).resolve()
        if not full.is_relative_to(self.root):
            raise PermissionError(f"outside the tree: {remote_path}")
        return full.read_bytes()

    def snapshot(self) -> dict[str, bytes]:
        return {p: self.read(p) for p in self.iter_paths()}
