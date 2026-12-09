"""Remote path normalization.

Remote paths are absolute, ``/``-separated, NFC-normalized, without empty, ``.`` or ``..``
segments and without a trailing slash (except the root ``/``). Every public entry point
normalizes paths with ``normalize_remote_path`` before they reach a transport, so the fake server
and the manifest only ever see canonical paths.
"""

from __future__ import annotations

import unicodedata

from .errors import ValidationError

MAX_PATH_LEN = 1024
_FORBIDDEN = {"\x00", "\n", "\r"}


def normalize_remote_path(path: str) -> str:
    if not isinstance(path, str):
        raise ValidationError(f"path must be a string, got {type(path).__name__}")
    text = unicodedata.normalize("NFC", path.strip()).replace("\\", "/")
    if not text:
        raise ValidationError("empty path")
    if any(ch in text for ch in _FORBIDDEN):
        raise ValidationError("path contains control characters")
    if not text.startswith("/"):
        text = "/" + text
    parts = [p for p in text.split("/") if p]
    for part in parts:
        if part in (".", ".."):
            raise ValidationError(f"relative segment in path: {path!r}")
    result = "/" + "/".join(parts)
    if len(result) > MAX_PATH_LEN:
        raise ValidationError("path too long")
    return result


def parent_of(path: str) -> str:
    norm = normalize_remote_path(path)
    if norm == "/":
        return "/"
    head = norm.rsplit("/", 1)[0]
    return head or "/"


def join(base: str, *names: str) -> str:
    return normalize_remote_path("/".join([base, *names]))


def is_within(path: str, prefix: str) -> bool:
    """True if ``path`` equals ``prefix`` or lies below it (segment-wise, not string-wise)."""
    p, pre = normalize_remote_path(path), normalize_remote_path(prefix)
    return pre == "/" or p == pre or p.startswith(pre + "/")
