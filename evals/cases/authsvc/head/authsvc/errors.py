"""Exception hierarchy.

Authentication failures are always a subclass of :class:`AuthError`: callers at the edge
(``middleware``, ``cli``) catch ``AuthError`` and turn it into "not authenticated" without having to
know which check failed. Lookups of a missing record raise :class:`NotFound`; malformed input raises
:class:`ValidationError`.
"""

from __future__ import annotations


class AuthError(Exception):
    """Base class of every authentication or authorization failure."""

    code = "auth_error"


class InvalidCredentials(AuthError):
    code = "invalid_credentials"


class AccountDisabled(AuthError):
    code = "account_disabled"


class InvalidToken(AuthError):
    """The token is unknown, malformed or of the wrong kind."""

    code = "invalid_token"


class TokenExpired(InvalidToken):
    code = "token_expired"


class TokenRevoked(InvalidToken):
    code = "token_revoked"


class TokenReuseDetected(TokenRevoked):
    """A refresh token that was already exchanged was presented again; its family is now revoked."""

    code = "token_reuse"


class PermissionDenied(AuthError):
    code = "permission_denied"


class InsufficientScope(PermissionDenied):
    """The user may do it, but the credential used for the request was issued for less."""

    code = "insufficient_scope"


class RateLimited(AuthError):
    code = "rate_limited"

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class NotFound(Exception):
    """A record that was asked for by id does not exist."""


class Conflict(Exception):
    """A unique value (user name, e-mail address) is already taken."""


class ValidationError(ValueError):
    """Input that does not have the required form."""
