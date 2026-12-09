"""Transport interface.

A ``Transport`` opens ``Session`` objects; a session is one logical connection to the sync
server. Sessions are expensive (TLS handshake, auth) and the server limits how many a client may
hold open, so callers never open them directly: they go through ``pool.SessionPool``.

Session contract:

* every method takes ``timeout_s`` (float seconds) and raises ``errors.TransportError``
  subclasses on failure;
* after an error whose ``breaks_session`` is true the session is dead: every further call raises
  ``ConnectionLost`` and the session must be released with ``discard=True``;
* ``close()`` is idempotent; a closed session must not be used again.

Server semantics the operations rely on:

* ``put`` replaces the whole file and returns the new version (same bytes -> same file, so it can
  be repeated);
* ``delete`` of a path that does not exist succeeds (deleting twice is the same as once);
* ``move`` fails with ``NotFound`` if the source is gone and ``Conflict`` if the target exists;
* ``append`` adds bytes at the end and returns the new size (repeating it appends again);
* a ``ServerBusy`` answer may carry ``retry_after_ms``: the server refuses every request from the
  account until that time has passed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RemoteStat:
    path: str
    size: int
    version: int
    checksum: str


class Session:
    """One connection to the server. See the module docstring for the contract."""

    closed: bool = False

    def put(self, path: str, data: bytes, *, timeout_s: float) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def get(self, path: str, *, timeout_s: float) -> bytes:  # pragma: no cover - interface
        raise NotImplementedError

    def delete(self, path: str, *, timeout_s: float) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def move(self, src: str, dst: str, *, timeout_s: float) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def append(self, path: str, data: bytes, *, timeout_s: float) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def stat(self, path: str, *, timeout_s: float) -> RemoteStat:  # pragma: no cover - interface
        raise NotImplementedError

    def listdir(self, prefix: str, *, timeout_s: float) -> list[RemoteStat]:  # pragma: no cover - interface
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class Transport:
    """Factory for sessions."""

    def open_session(self, *, connect_timeout_s: float) -> Session:  # pragma: no cover - interface
        raise NotImplementedError
