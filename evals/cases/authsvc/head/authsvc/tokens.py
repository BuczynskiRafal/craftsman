"""Opaque bearer tokens.

A token is a kind prefix followed by 32 random bytes in URL-safe base64, e.g. ``ses_Xy...``. The
raw value is handed to the client exactly once; the database only ever stores :func:`hash_token`
of it and every lookup goes through that hash. Never log a raw token; use :func:`mask`.

API tokens carry the id of their row: ``ak_<id>.<secret>``. The row stores the hash of the secret
part, so a token is found by primary key and then compared in constant time. API tokens created
before ids were embedded (``ak_<secret>``) are still accepted and looked up by the hash of the
whole value.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid

from .errors import InvalidToken

SESSION = "ses_"
API = "ak_"
REFRESH = "rt_"
KINDS = {SESSION: "session", API: "api_token", REFRESH: "refresh_token"}

TOKEN_BYTES = 32


def new_secret() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def generate(prefix: str) -> str:
    if prefix not in KINDS:
        raise ValueError(f"unknown token prefix {prefix!r}")
    return prefix + new_secret()


def hash_token(token: str) -> str:
    """The stored form of ``token``: hex SHA-256 of the value as given."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def format_api_token(token_id: int, secret: str) -> str:
    return f"{API}{token_id}.{secret}"


def split_api_token(token: str) -> tuple[int | None, str]:
    """``(id, secret)`` of an API token; ``(None, token)`` for one without an embedded id.

    The secret is URL-safe base64 (see :func:`new_secret`), which never contains a dot, so the
    first dot separates the id from the secret.
    """
    if not token.startswith(API):
        raise InvalidToken("not an API token")
    head, dot, secret = token[len(API):].partition(".")
    if not dot:
        return None, token
    if not (head.isascii() and head.isdigit()) or len(head) > 18 or not secret:
        raise InvalidToken("malformed API token")
    return int(head), secret


def new_family_id() -> str:
    return uuid.uuid4().hex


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
