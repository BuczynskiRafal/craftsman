"""Content checksums (hex SHA-256), used by the manifest and the planner."""

from __future__ import annotations

import hashlib

EMPTY = hashlib.sha256(b"").hexdigest()


def sha256_hex(data: bytes) -> str:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("checksum needs bytes")
    return hashlib.sha256(bytes(data)).hexdigest()


def same_content(data: bytes, checksum: str | None) -> bool:
    return checksum is not None and sha256_hex(data) == checksum
