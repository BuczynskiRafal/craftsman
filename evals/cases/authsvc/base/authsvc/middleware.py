"""Turn the credentials of an HTTP request into a :class:`~authsvc.principal.Principal`.

Accepted credentials, in this order: ``Authorization: Bearer <token>`` with an API token or a
session token, then the ``session`` cookie. Any :class:`~authsvc.errors.AuthError` means "not
authenticated"; the caller answers 401.
"""

from __future__ import annotations

from typing import Mapping

from . import tokens
from .errors import AuthError, InvalidToken, PermissionDenied
from .principal import Principal
from .service import AuthService

SESSION_COOKIE = "session"


def bearer_token(headers: Mapping[str, str]) -> str | None:
    for name, value in headers.items():
        if name.lower() == "authorization":
            scheme, _, credential = value.strip().partition(" ")
            if scheme.lower() == "bearer" and credential.strip():
                return credential.strip()
            return None
    return None


class Authenticator:
    def __init__(self, service: AuthService) -> None:
        self.service = service

    def _from_token(self, token: str) -> Principal:
        kind = tokens.kind_of(token)
        if kind == "api_token":
            record = self.service.authenticate_api_token(token)
            return self.service.principal(record.user_id, "api_token", record.id)
        if kind == "session":
            session = self.service.authenticate_session(token)
            return self.service.principal(session.user_id, "session", session.id)
        raise InvalidToken("unsupported credential")

    def authenticate(self, headers: Mapping[str, str], cookies: Mapping[str, str] | None = None) -> Principal | None:
        """The principal of the request, or None when it carries no valid credential."""
        token = bearer_token(headers)
        if token is None and cookies:
            token = cookies.get(SESSION_COOKIE)
        if not token:
            return None
        try:
            return self._from_token(token)
        except AuthError:
            return None

    @staticmethod
    def require(principal: Principal | None, permission: str) -> Principal:
        if principal is None:
            raise PermissionDenied("not authenticated")
        if not principal.can(permission):
            raise PermissionDenied(f"{principal.username} lacks {permission}")
        return principal
