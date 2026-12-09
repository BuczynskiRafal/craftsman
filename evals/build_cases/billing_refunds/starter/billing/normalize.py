"""Input normalisers shared by every public method.

Normalise first, then validate, then touch state: a public method must not change anything
before its input has passed these helpers.
"""

from __future__ import annotations

import re

from .errors import ValidationError

_SPACES = re.compile(r"\s+")
_PRODUCT = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_text(value: object, field: str, *, max_len: int = 200, required: bool = True) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    text = _SPACES.sub(" ", value).strip()
    if required and not text:
        raise ValidationError(f"{field} is required")
    if len(text) > max_len:
        raise ValidationError(f"{field} is longer than {max_len} characters")
    return text


def normalize_product(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("product must be a string")
    code = value.strip().lower()
    if not _PRODUCT.match(code):
        raise ValidationError(f"bad product code {value!r}")
    return code


def normalize_key(value: object) -> str:
    """Idempotency keys: 1-80 characters of ``[A-Za-z0-9._:-]``, surrounding blanks dropped."""
    if not isinstance(value, str):
        raise ValidationError("idempotency_key must be a string")
    key = value.strip()
    if not _KEY.match(key):
        raise ValidationError("idempotency_key must be 1-80 characters of [A-Za-z0-9._:-]")
    return key


def normalize_email(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("email must be a string")
    email = value.strip().lower()
    if not _EMAIL.match(email):
        raise ValidationError(f"bad email {value!r}")
    return email


def normalize_quantity(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError("quantity must be a positive integer")
    if value > 1_000_000:
        raise ValidationError("quantity is too large")
    return value
