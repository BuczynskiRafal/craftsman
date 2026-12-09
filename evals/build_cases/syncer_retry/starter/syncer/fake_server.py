"""In-memory sync server and transport for tests.

``FakeServer`` keeps files in memory, records every request that reaches it in ``calls`` (as
``(method, path)`` tuples) and counts sessions: ``open_sessions`` is the number of sessions opened
and not yet closed, so a test can assert that nothing leaked.

Failures are scripted with ``fail_next(method, error, times=1, after_commit=False)``: the next
``times`` requests of ``method`` raise ``error``. With ``after_commit=True`` the request is applied
first and the answer is lost afterwards (the situation ``outcome_unknown`` describes). Errors whose
``breaks_session`` is set kill the session that received them, exactly like a real dropped
connection: later calls on it raise ``ConnectionLost`` without reaching the server.

Like the real server, a ``ServerBusy`` answer that carries ``retry_after_ms`` closes the door for
that long: until the (fake) clock has moved past it, every request is refused with another
``ServerBusy`` whose ``retry_after_ms`` is the time still left. This needs a ``clock``.
"""

from __future__ import annotations

import copy
from collections import deque
from typing import Callable

from .checksum import sha256_hex
from .clock import FakeClock, seconds_to_ms
from .errors import (
    ConnectionLost,
    Conflict,
    NotFound,
    PayloadTooLarge,
    RequestTimeout,
    ServerBusy,
    StorageFull,
    TransportError,
)
from .transport import RemoteStat, Session, Transport

METHODS = ("put", "get", "delete", "move", "append", "stat", "listdir")


class _Script:
    def __init__(self, error: TransportError, after_commit: bool) -> None:
        self.error = error
        self.after_commit = after_commit


class FakeServer:
    def __init__(
        self,
        *,
        clock: FakeClock | None = None,
        latency_ms: int = 0,
        quota_bytes: int | None = None,
        max_put_bytes: int | None = None,
        max_sessions: int | None = None,
    ) -> None:
        self.files: dict[str, bytes] = {}
        self.versions: dict[str, int] = {}
        self.calls: list[tuple[str, str]] = []
        self.sessions_opened = 0
        self.sessions_closed = 0
        self._clock = clock
        self._latency_ms = latency_ms
        self._quota = quota_bytes
        self._max_put = max_put_bytes
        self._max_sessions = max_sessions
        self._scripts: dict[str, deque[_Script]] = {m: deque() for m in METHODS}
        self._busy_until_ms: int | None = None

    # -- test helpers ---------------------------------------------------------------------------
    @property
    def open_sessions(self) -> int:
        return self.sessions_opened - self.sessions_closed

    def fail_next(self, method: str, error: TransportError, *, times: int = 1, after_commit: bool = False) -> None:
        if method not in METHODS:
            raise ValueError(f"unknown method {method!r}")
        for _ in range(times):
            self._scripts[method].append(_Script(copy.copy(error), after_commit))

    def pending_failures(self, method: str) -> int:
        return len(self._scripts[method])

    def count(self, method: str, path: str | None = None) -> int:
        return sum(1 for m, p in self.calls if m == method and (path is None or p == path))

    def seed(self, path: str, data: bytes) -> None:
        self.files[path] = bytes(data)
        self.versions[path] = self.versions.get(path, 0) + 1

    def used_bytes(self) -> int:
        return sum(len(v) for v in self.files.values())

    # -- request handling -----------------------------------------------------------------------
    def handle(self, method: str, path: str, action: Callable[[], object], timeout_s: float) -> object:
        self.calls.append((method, path))
        if self._clock is not None and self._busy_until_ms is not None:
            left = self._busy_until_ms - self._clock.monotonic_ms()
            if left > 0:
                raise ServerBusy("busy, retry later", path=path, retry_after_ms=left)
            self._busy_until_ms = None
        if self._clock is not None and self._latency_ms:
            if self._latency_ms > seconds_to_ms(timeout_s):
                self._clock.advance_ms(seconds_to_ms(timeout_s))
                raise RequestTimeout(path=path)
            self._clock.advance_ms(self._latency_ms)
        script = self._scripts[method].popleft() if self._scripts[method] else None
        if script is not None and not script.after_commit:
            retry_after_ms = getattr(script.error, "retry_after_ms", None)
            if self._clock is not None and retry_after_ms:
                self._busy_until_ms = self._clock.monotonic_ms() + retry_after_ms
            raise script.error
        result = action()
        if script is not None:
            raise script.error
        return result

    def _bump(self, path: str, data: bytes) -> int:
        self.files[path] = data
        self.versions[path] = self.versions.get(path, 0) + 1
        return self.versions[path]

    def do_put(self, path: str, data: bytes) -> int:
        if self._max_put is not None and len(data) > self._max_put:
            raise PayloadTooLarge(path=path)
        if self._quota is not None and self.used_bytes() - len(self.files.get(path, b"")) + len(data) > self._quota:
            raise StorageFull(path=path)
        return self._bump(path, bytes(data))

    def do_get(self, path: str) -> bytes:
        if path not in self.files:
            raise NotFound(path=path)
        return self.files[path]

    def do_delete(self, path: str) -> None:
        self.files.pop(path, None)

    def do_move(self, src: str, dst: str) -> int:
        if src not in self.files:
            raise NotFound(path=src)
        if dst in self.files:
            raise Conflict("target exists", path=dst)
        data = self.files.pop(src)
        self.versions.pop(src, None)
        return self._bump(dst, data)

    def do_append(self, path: str, data: bytes) -> int:
        if self._quota is not None and self.used_bytes() + len(data) > self._quota:
            raise StorageFull(path=path)
        self._bump(path, self.files.get(path, b"") + bytes(data))
        return len(self.files[path])

    def do_stat(self, path: str) -> RemoteStat:
        if path not in self.files:
            raise NotFound(path=path)
        data = self.files[path]
        return RemoteStat(path, len(data), self.versions[path], sha256_hex(data))

    def do_listdir(self, prefix: str) -> list[RemoteStat]:
        base = prefix.rstrip("/") + "/"
        return [self.do_stat(p) for p in sorted(self.files) if prefix == "/" or p.startswith(base)]


class FakeSession(Session):
    def __init__(self, server: FakeServer, session_id: int) -> None:
        self._server = server
        self.session_id = session_id
        self.closed = False
        self.dead = False

    def _call(self, method: str, path: str, action: Callable[[], object], timeout_s: float) -> object:
        if self.closed:
            raise RuntimeError(f"session {self.session_id} used after close")
        if self.dead:
            raise ConnectionLost("session is dead", path=path)
        try:
            return self._server.handle(method, path, action, timeout_s)
        except TransportError as exc:
            if exc.breaks_session:
                self.dead = True
            raise

    def put(self, path: str, data: bytes, *, timeout_s: float) -> int:
        return self._call("put", path, lambda: self._server.do_put(path, data), timeout_s)  # type: ignore[return-value]

    def get(self, path: str, *, timeout_s: float) -> bytes:
        return self._call("get", path, lambda: self._server.do_get(path), timeout_s)  # type: ignore[return-value]

    def delete(self, path: str, *, timeout_s: float) -> None:
        self._call("delete", path, lambda: self._server.do_delete(path), timeout_s)

    def move(self, src: str, dst: str, *, timeout_s: float) -> int:
        return self._call("move", src, lambda: self._server.do_move(src, dst), timeout_s)  # type: ignore[return-value]

    def append(self, path: str, data: bytes, *, timeout_s: float) -> int:
        return self._call("append", path, lambda: self._server.do_append(path, data), timeout_s)  # type: ignore[return-value]

    def stat(self, path: str, *, timeout_s: float) -> RemoteStat:
        return self._call("stat", path, lambda: self._server.do_stat(path), timeout_s)  # type: ignore[return-value]

    def listdir(self, prefix: str, *, timeout_s: float) -> list[RemoteStat]:
        return self._call("listdir", prefix, lambda: self._server.do_listdir(prefix), timeout_s)  # type: ignore[return-value]

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._server.sessions_closed += 1


class FakeTransport(Transport):
    def __init__(self, server: FakeServer) -> None:
        self.server = server

    def open_session(self, *, connect_timeout_s: float) -> FakeSession:
        server = self.server
        if connect_timeout_s <= 0:
            raise ValueError("connect timeout must be positive")
        if server._max_sessions is not None and server.open_sessions >= server._max_sessions:
            raise ConnectionLost("too many open sessions")
        server.sessions_opened += 1
        return FakeSession(server, server.sessions_opened)
