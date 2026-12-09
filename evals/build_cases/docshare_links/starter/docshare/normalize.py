"""Input normalization. Service methods normalize user text before storing or
indexing it, so the same rules apply to titles, comments and search queries."""

from __future__ import annotations

import re
import unicodedata

from .errors import ValidationError

MAX_TITLE = 200
MAX_COMMENT = 5000
MAX_CONTENT = 1_000_000
_WS = re.compile(r"\s+")
_USER_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def fold(text: str) -> str:
    """Case- and accent-insensitive form used by search."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold()


def normalize_title(title: object) -> str:
    if not isinstance(title, str):
        raise ValidationError("title must be a string")
    text = _WS.sub(" ", unicodedata.normalize("NFC", title)).strip()
    if not text:
        raise ValidationError("title must not be empty")
    if len(text) > MAX_TITLE:
        raise ValidationError(f"title longer than {MAX_TITLE} characters")
    return text


def normalize_comment(body: object) -> str:
    if not isinstance(body, str):
        raise ValidationError("comment must be a string")
    text = unicodedata.normalize("NFC", body).strip()
    if not text:
        raise ValidationError("comment must not be empty")
    if len(text) > MAX_COMMENT:
        raise ValidationError(f"comment longer than {MAX_COMMENT} characters")
    return text


def normalize_content(content: object) -> str:
    if not isinstance(content, str):
        raise ValidationError("content must be a string")
    text = unicodedata.normalize("NFC", content).replace("\r\n", "\n")
    if len(text) > MAX_CONTENT:
        raise ValidationError("content too large")
    return text


def normalize_user_id(user_id: object) -> str:
    if not isinstance(user_id, str):
        raise ValidationError("user id must be a string")
    text = user_id.strip().lower()
    if not _USER_ID.match(text):
        raise ValidationError(f"invalid user id: {user_id!r}")
    return text


def slugify(name: str) -> str:
    folded = fold(name)
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return slug or "workspace"
