"""The target lock.

deploy, rollback, prune and retire change what is live or what is on disk, so they run under
DeployLock. The lock is a file created with O_EXCL that records who holds it; a lock older than
``stale_after`` seconds is considered abandoned (its process died) and is broken.
"""

import json
import os
import socket

from .clock import Clock, iso
from .errors import LockError


class DeployLock:
    def __init__(self, path, clock=None, stale_after=3600, owner=None):
        self.path = path
        self.clock = clock or Clock()
        self.stale_after = stale_after
        self.owner = owner or f"{os.getpid()}@{socket.gethostname()}"
        self.held = False

    def _record(self):
        return {"owner": self.owner, "pid": os.getpid(), "at": self.clock.now()}

    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self._record(), fh)
        return True

    def holder(self):
        """The record of the current holder, or None when the lock is free."""
        try:
            with open(self.path, encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return None
        except (ValueError, OSError):
            return {"owner": "unknown", "pid": None, "at": 0.0}

    def is_stale(self, record):
        return self.clock.now() - float(record.get("at") or 0.0) > self.stale_after

    def acquire(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        if self._try_create():
            self.held = True
            return self
        record = self.holder()
        if record is not None and self.is_stale(record):
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            if self._try_create():
                self.held = True
                return self
            record = self.holder()
        since = iso(float(record.get("at") or 0.0)) if record else "?"
        who = record.get("owner") if record else "?"
        raise LockError(f"target is locked by {who} since {since} ({self.path})")

    def release(self):
        if not self.held:
            return
        self.held = False
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()
        return False
