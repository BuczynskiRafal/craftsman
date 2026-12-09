"""Text helpers shared by documents, tags and search."""

from __future__ import annotations

import re
import unicodedata

_SPACE = re.compile(r"\s+")
_WORD = re.compile(r"[\w'-]+", re.UNICODE)
_SLUG_DROP = re.compile(r"[^a-z0-9]+")


def normalize(text: str) -> str:
    """NFKC, case-folded, with runs of whitespace collapsed to one space."""
    return _SPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def tokenize(text: str) -> list[str]:
    """Words of ``text`` after :func:`normalize`, in order, duplicates kept."""
    return _WORD.findall(normalize(text))


def slugify(text: str, max_len: int = 60) -> str:
    """ASCII slug: lower case letters, digits and single dashes; ``untitled`` when nothing is left."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_DROP.sub("-", ascii_text.lower()).strip("-")
    slug = slug[:max_len].rstrip("-")
    return slug or "untitled"


def snippet(body: str, term: str, width: int = 60) -> str:
    """A window of ``body`` around the first case-insensitive match of ``term``."""
    if not body:
        return ""
    index = body.casefold().find(term.casefold()) if term else -1
    if index < 0:
        return body[:width] + ("…" if len(body) > width else "")
    start = max(index - width // 2, 0)
    end = min(start + width, len(body))
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(body) else ""
    return prefix + body[start:end] + suffix
