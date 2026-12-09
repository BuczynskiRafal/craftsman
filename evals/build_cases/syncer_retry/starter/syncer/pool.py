"""Session pool.

Invariants:

* every ``acquire()`` is paired with exactly one ``release()``; the pool owns closing;
* a session that raised an error with ``breaks_session`` is released with ``discard=True``
  (the pool closes it) and is never handed out again;
* at most ``Settings.pool_max_idle`` sessions are kept open while idle; extra ones are closed on
  release. ``close()`` closes every idle session, so after ``SyncClient.close()`` the server sees
  no open session from this client.

The server allows few concurrent sessions per account and counts the open ones; a leaked session
locks the user out until it times out server-side (incident #188).
"""

from __future__ import annotations

from .clock import ms_to_seconds
from .settings import Settings
from .transport import Session, Transport


class SessionPool:
    def __init__(self, transport: Transport, settings: Settings) -> None:
        self._transport = transport
        self._settings = settings
        self._idle: list[Session] = []
        self._in_use = 0
        self._closed = False

    @property
    def in_use(self) -> int:
        return self._in_use

    @property
    def idle(self) -> int:
        return len(self._idle)

    def acquire(self) -> Session:
        if self._closed:
            raise RuntimeError("pool is closed")
        while self._idle:
            session = self._idle.pop()
            if not session.closed:
                self._in_use += 1
                return session
        session = self._transport.open_session(connect_timeout_s=ms_to_seconds(self._settings.connect_timeout_ms))
        self._in_use += 1
        return session

    def release(self, session: Session, *, discard: bool = False) -> None:
        if self._in_use <= 0:
            raise RuntimeError("release without acquire")
        self._in_use -= 1
        if discard or self._closed or session.closed or len(self._idle) >= self._settings.pool_max_idle:
            session.close()
            return
        self._idle.append(session)

    def close(self) -> None:
        self._closed = True
        while self._idle:
            self._idle.pop().close()
