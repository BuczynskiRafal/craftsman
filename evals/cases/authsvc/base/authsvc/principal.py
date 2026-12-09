"""Who is making a request, as established by :mod:`authsvc.middleware`."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    via: str  # "session" or "api_token"
    credential_id: int
    permissions: frozenset[str] = field(default_factory=frozenset)

    def can(self, permission: str) -> bool:
        return permission in self.permissions


ANONYMOUS_ID = 0
