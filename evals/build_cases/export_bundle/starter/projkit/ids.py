"""Identifier generation.

Project ids look like ``p-3f9a1c0b7d2e`` (``p-`` plus 12 lowercase hex digits).
Workspaces take an ``id_factory`` so tests can get predictable ids.
"""

from __future__ import annotations

import re
import secrets
from typing import Callable

from .errors import ValidationError

PROJECT_ID_RE = re.compile(r"^p-[0-9a-f]{12}$")

IdFactory = Callable[[], str]


def new_project_id() -> str:
    return "p-" + secrets.token_hex(6)


class SequentialIds:
    """Deterministic id factory: ``p-000000000001``, ``p-000000000002``, ..."""

    def __init__(self, start: int = 1) -> None:
        self._next = start

    def __call__(self) -> str:
        value = f"p-{self._next:012x}"
        self._next += 1
        return value


def check_project_id(value: object) -> str:
    if not isinstance(value, str) or not PROJECT_ID_RE.match(value):
        raise ValidationError(f"invalid project id: {value!r}")
    return value
