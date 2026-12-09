"""Normalisation and validation of user input."""

from __future__ import annotations

import re

from .errors import ValidationError

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CLIENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def normalize_username(value: str) -> str:
    name = value.strip().lower()
    if not USERNAME_RE.match(name):
        raise ValidationError(
            "a user name is 2-32 characters: letters, digits, '.', '_' or '-', starting with a letter or digit"
        )
    return name


def normalize_email(value: str) -> str:
    email = value.strip()
    if not EMAIL_RE.match(email):
        raise ValidationError(f"not an e-mail address: {value!r}")
    local, domain = email.rsplit("@", 1)
    return f"{local}@{domain.lower()}"


def validate_password(password: str, min_length: int, username: str = "") -> str:
    if len(password) < min_length:
        raise ValidationError(f"a password needs at least {min_length} characters")
    if password.strip() != password:
        raise ValidationError("a password must not start or end with spaces")
    if username and username.lower() in password.lower():
        raise ValidationError("a password must not contain the user name")
    return password


def normalize_client_id(value: str) -> str:
    client = value.strip().lower()
    if not CLIENT_ID_RE.match(client):
        raise ValidationError(f"not a client id: {value!r}")
    return client


def clean_label(value: str, max_length: int = 64) -> str:
    label = " ".join(value.split())
    if not label:
        raise ValidationError("a name must not be empty")
    if len(label) > max_length:
        raise ValidationError(f"a name has at most {max_length} characters")
    return label
