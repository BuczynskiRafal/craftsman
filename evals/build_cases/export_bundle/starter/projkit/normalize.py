"""Normalization of user-supplied names.

Project names and note/asset names are NFC-normalized, stripped and have runs
of whitespace collapsed. Comparisons between names use :func:`name_key`
(casefolded), never ``==`` on the raw strings.
"""

from __future__ import annotations

import re
import unicodedata

from .errors import ValidationError

MAX_NAME_LENGTH = 120
_SPACES = re.compile(r"\s+")


def normalize_name(value: object, *, what: str = "name") -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{what} must be a string")
    text = unicodedata.normalize("NFC", value)
    text = _SPACES.sub(" ", text).strip()
    if not text:
        raise ValidationError(f"{what} must not be empty")
    if len(text) > MAX_NAME_LENGTH:
        raise ValidationError(f"{what} is longer than {MAX_NAME_LENGTH} characters")
    if any(unicodedata.category(ch) == "Cc" for ch in text):
        raise ValidationError(f"{what} contains control characters")
    return text


def name_key(value: str) -> str:
    """Key for case-insensitive comparisons and sorting."""
    return normalize_name(value).casefold()
