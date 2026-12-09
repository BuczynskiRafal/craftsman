"""Identifiers and secrets.

* Record ids are short, prefixed and deterministic per service instance
  (``doc-1``, ``ws-2``) so audit logs and tests are readable.
* Bearer secrets (today: API keys; the rule is about any credential that grants
  access by possession) come from ``new_secret`` and are stored only as
  ``hash_secret`` digests. The plaintext is returned to the caller exactly once
  and must never be stored, logged or written to the audit log; use
  ``fingerprint`` when a log line needs to correlate a secret.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading


class IdFactory:
    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._lock = threading.Lock()

    def next(self, prefix: str) -> str:
        with self._lock:
            value = self._counters.get(prefix, 0) + 1
            self._counters[prefix] = value
        return f"{prefix}-{value}"

    def state(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counters)

    def restore(self, counters: dict[str, int]) -> None:
        with self._lock:
            self._counters = {str(k): int(v) for k, v in counters.items()}


def new_secret(nbytes: int = 24) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def secret_matches(secret: str, digest: str) -> bool:
    return hmac.compare_digest(hash_secret(secret), digest)


def fingerprint(secret: str) -> str:
    """Short, non-reversible tag safe to put in logs."""
    return hash_secret(secret)[:10]
