"""Who is making a request, as established by :mod:`authsvc.middleware`."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import scopes as scopes_mod
from .scopes import Scopes


@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    via: str  # "session" or "api_token"
    credential_id: int
    permissions: frozenset[str] = field(default_factory=frozenset)
    scopes: Scopes | None = None

    def can(self, permission: str) -> bool:
        """The user's roles grant ``permission`` and the credential's scopes cover it."""
        return permission in self.permissions and scopes_mod.allows(self.scopes, permission)

    def lacks_scope(self, permission: str) -> bool:
        return permission in self.permissions and not scopes_mod.allows(self.scopes, permission)


ANONYMOUS_ID = 0
