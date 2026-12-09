"""Per-account usage of discount rules.

Every checkout that got a discount records one entry ``(account_id, rule_id, ref)`` per rule;
``ref`` names the checkout, so that its uses can be given back together when the order is
cancelled (:meth:`UsageLedger.release`). A rule's ``per_account_limit`` is checked against
:meth:`UsageLedger.count`.

The ledger is shared by all request threads and, with a path, by every process using the data
directory (the web process and CLI runs). Every operation therefore holds ``self._lock`` and a
lock file next to the ledger, and reads the file again before it counts or changes anything; a
change is saved at once (temporary file + ``os.replace``), like ``storage.jsonfile`` does.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Iterator


class UsageLedger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else None
        self._lock = threading.Lock()
        self._entries: list[dict] = []

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        with self._lock:
            if self.path is None:
                yield
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.path.with_name(self.path.name + ".lock"), os.O_CREAT | os.O_RDWR)
            try:
                try:
                    import fcntl
                except ImportError:  # Windows: in-process lock only
                    fcntl = None
                if fcntl is not None:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                if self.path.exists():
                    self._entries = json.loads(self.path.read_text(encoding="utf-8"))
                else:
                    self._entries = []
                yield
            finally:
                os.close(fd)

    def count(self, account_id: str, rule_id: str) -> int:
        with self._locked():
            return sum(1 for e in self._entries if e["account_id"] == account_id and e["rule_id"] == rule_id)

    def record(self, account_id: str, rule_id: str, ref: str) -> None:
        with self._locked():
            self._entries.append({"account_id": account_id, "rule_id": rule_id, "ref": ref})
            self._save()

    def release(self, ref: str) -> int:
        """Remove the entries recorded with ``ref``; returns how many there were."""
        with self._locked():
            kept = [e for e in self._entries if e["ref"] != ref]
            released = len(self._entries) - len(kept)
            self._entries = kept
            if released:
                self._save()
            return released

    def entries_for(self, account_id: str) -> list[dict]:
        with self._locked():
            return [dict(e) for e in self._entries if e["account_id"] == account_id]

    def _save(self) -> None:
        if self.path is None:
            return
        fd, tmp = tempfile.mkstemp(prefix=".usage.", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._entries, fh, indent=1)
                fh.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise
