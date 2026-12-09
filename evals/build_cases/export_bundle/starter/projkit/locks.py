"""Advisory file locks.

A lock is a file created with ``O_CREAT | O_EXCL`` holding the owner and the
time it was taken (from the injected clock). A lock older than ``stale_after``
seconds is considered abandoned (a crashed process) and is broken. Locks are not
re-entrant. Workspace-level structure changes take the workspace lock; writes to
a project's files take that project's lock.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import Iterator

from .clock import Clock, isoformat, parse_iso
from .errors import LockTimeout, ValidationError

DEFAULT_STALE_AFTER = 300.0


class FileLock:
    def __init__(self, path: Path | str, *, clock: Clock, owner: str = "projkit",
                 stale_after: float = DEFAULT_STALE_AFTER) -> None:
        self.path = Path(path)
        self.clock = clock
        self.owner = owner
        self.stale_after = stale_after
        self._held = False

    @property
    def held(self) -> bool:
        return self._held

    def acquire(self) -> None:
        if self._held:
            raise LockTimeout(f"lock already held by this object: {self.path}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                if self._break_if_stale():
                    continue
                raise LockTimeout(f"locked by {self._describe()}: {self.path}") from None
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"owner": self.owner, "since": isoformat(self.clock.now())}, fh)
            self._held = True
            return
        raise LockTimeout(f"could not take lock: {self.path}")

    def release(self) -> None:
        if not self._held:
            return
        self._held = False
        with contextlib.suppress(FileNotFoundError):
            self.path.unlink()

    def __enter__(self) -> "FileLock":
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _describe(self) -> str:
        info = self._read()
        return f"{info.get('owner', '?')} since {info.get('since', '?')}"

    def _break_if_stale(self) -> bool:
        info = self._read()
        try:
            since = parse_iso(info["since"])
        except (KeyError, ValidationError):
            return False
        age = (self.clock.now() - since).total_seconds()
        if age < self.stale_after:
            return False
        with contextlib.suppress(FileNotFoundError):
            self.path.unlink()
        return True


@contextlib.contextmanager
def locked(path: Path | str, *, clock: Clock, owner: str = "projkit") -> Iterator[FileLock]:
    lock = FileLock(path, clock=clock, owner=owner)
    with lock:
        yield lock
