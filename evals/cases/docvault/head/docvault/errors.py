"""Exception hierarchy.

Every error a handler may raise derives from :class:`DocVaultError`. ``App.handle`` turns it into
a response with the error's ``status`` and ``code``; anything else becomes a 500.
"""

from __future__ import annotations


class DocVaultError(Exception):
    """Base class; carries an HTTP-like status and a stable machine-readable code."""

    status = 500
    code = "internal"

    def __init__(self, message: str = "", **details: object) -> None:
        super().__init__(message or self.code)
        self.message = message or self.code
        self.details = details

    def to_body(self) -> dict:
        body: dict = {"error": self.code, "message": self.message}
        if self.details:
            body["details"] = dict(self.details)
        return body


class BadRequest(DocVaultError):
    status = 400
    code = "bad_request"


class Unauthorized(DocVaultError):
    status = 401
    code = "unauthorized"


class Forbidden(DocVaultError):
    status = 403
    code = "forbidden"


class NotFound(DocVaultError):
    status = 404
    code = "not_found"


class MethodNotAllowed(DocVaultError):
    status = 405
    code = "method_not_allowed"


class Conflict(DocVaultError):
    status = 409
    code = "conflict"


class QuotaExceeded(DocVaultError):
    status = 413
    code = "quota_exceeded"
