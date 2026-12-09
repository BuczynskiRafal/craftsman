"""Checks of user input shared by the CLI and the library."""

from __future__ import annotations

import re

from paystream import tax
from paystream.errors import ValidationError

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_CODE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def email(text: str) -> str:
    value = text.strip()
    if not _EMAIL.match(value):
        raise ValidationError(f"not an email address: {text!r}")
    return value.lower()


def name(text: str) -> str:
    value = " ".join(text.split())
    if not value or len(value) > 120:
        raise ValidationError("a name must have 1 to 120 characters")
    return value


def region(text: str) -> str:
    value = text.strip().upper()
    if value not in tax.known_regions():
        raise ValidationError(f"unknown region {text!r}; known: {', '.join(tax.known_regions())}")
    return value


def plan_code(text: str) -> str:
    value = text.strip().lower()
    if not _CODE.match(value):
        raise ValidationError(f"not a plan code: {text!r}")
    return value


def quantity(value: int) -> int:
    if not 1 <= value <= 10_000:
        raise ValidationError(f"quantity must be between 1 and 10000, got {value}")
    return value
