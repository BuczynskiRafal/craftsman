"""Password hashing with a versioned storage format.

A stored hash looks like ``pbkdf2$<version>$<iterations>$<salt>$<hash>`` (salt and hash in
URL-safe base64 without padding). Version 1 is PBKDF2-HMAC-SHA256, version 2 (current) is
PBKDF2-HMAC-SHA512. :func:`needs_rehash` tells the login code when a stored hash is older than the
current scheme or uses fewer iterations than configured, so it can be upgraded on the next
successful login.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass

CURRENT_VERSION = 2
_ALGORITHMS = {1: "sha256", 2: "sha512"}
SALT_BYTES = 16


@dataclass(frozen=True)
class ParsedHash:
    version: int
    iterations: int
    salt: bytes
    digest: bytes


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def parse(encoded: str) -> ParsedHash:
    try:
        scheme, version, iterations, salt, digest = encoded.split("$")
        if scheme != "pbkdf2":
            raise ValueError(scheme)
        parsed = ParsedHash(int(version), int(iterations), _unb64(salt), _unb64(digest))
    except (ValueError, TypeError) as exc:
        raise ValueError("unrecognised password hash") from exc
    if parsed.version not in _ALGORITHMS:
        raise ValueError(f"unknown password hash version {parsed.version}")
    return parsed


def _derive(password: str, salt: bytes, iterations: int, version: int) -> bytes:
    return hashlib.pbkdf2_hmac(_ALGORITHMS[version], password.encode("utf-8"), salt, iterations)


def hash_password(password: str, iterations: int, version: int = CURRENT_VERSION) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(password, salt, iterations, version)
    return f"pbkdf2${version}${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        parsed = parse(encoded)
    except ValueError:
        return False
    candidate = _derive(password, parsed.salt, parsed.iterations, parsed.version)
    return hmac.compare_digest(candidate, parsed.digest)


def needs_rehash(encoded: str, iterations: int) -> bool:
    try:
        parsed = parse(encoded)
    except ValueError:
        return True
    return parsed.version < CURRENT_VERSION or parsed.iterations < iterations


def dummy_verify(password: str, iterations: int) -> None:
    """Spend about as long as a real verification; used when the user does not exist."""
    _derive(password, b"\0" * SALT_BYTES, iterations, CURRENT_VERSION)
