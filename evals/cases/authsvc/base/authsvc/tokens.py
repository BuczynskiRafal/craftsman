"""Opaque bearer tokens.

A token is a kind prefix followed by 32 random bytes in URL-safe base64, e.g. ``ses_Xy...``. The
raw value is handed to the client exactly once; the database only ever stores :func:`digest` of it
and every lookup goes through the digest. Never log a raw token; use :func:`mask`.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

SESSION = "ses_"
API = "ak_"
REFRESH = "rt_"
KINDS = {SESSION: "session", API: "api_token", REFRESH: "refresh_token"}

TOKEN_BYTES = 32


def generate(prefix: str) -> str:
    if prefix not in KINDS:
        raise ValueError(f"unknown token prefix {prefix!r}")
    return prefix + secrets.token_urlsafe(TOKEN_BYTES)


def digest(token: str) -> str:
    """The stored form of ``token``: hex SHA-256 of the whole value, prefix included."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def kind_of(token: str) -> str | None:
    for prefix, kind in KINDS.items():
        if token.startswith(prefix):
            return kind
    return None


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def mask(token: str) -> str:
    """A loggable form: the prefix and the first four characters of the random part."""
    for prefix in KINDS:
        if token.startswith(prefix):
            return token[: len(prefix) + 4] + "..."
    return "***"
