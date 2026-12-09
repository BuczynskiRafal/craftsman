"""The run lock: at most one run per state file at a time.

The lock is a file created with ``O_EXCL`` that holds the owner's pid and the time it was taken.
A lock older than ``stale_after`` seconds is considered abandoned (its run crashed) and is taken
over.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from jobrunner.clock import Clock, SystemClock
from jobrunner.errors import LockedError


class RunLock:
    def __init__(self, path: Path, clock: Clock | None = None, stale_after: float = 6 * 3600.0) -> None:
        self.path = Path(path)
        self.clock = clock or SystemClock()
        self.stale_after = stale_after
        self.held = False

    def info(self) -> dict[str, Any] | None:
        """The content of the lock file, or None when there is no (readable) lock."""
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    def _is_stale(self) -> bool:
        info = self.info()
        if info is None:
            return True
        return self.clock.now() - float(info.get("at", 0)) > self.stale_after

    def acquire(self) -> None:
        if self.held:
            raise RuntimeError("lock already held by this object")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                if not self._is_stale():
                    info = self.info() or {}
                    raise LockedError(f"another run holds {self.path} (pid {info.get('pid', '?')})") from None
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "at": self.clock.now()}, fh)
            self.held = True
            return
        raise LockedError(f"could not take {self.path}")

    def release(self) -> None:
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False

    def __enter__(self) -> "RunLock":
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()
