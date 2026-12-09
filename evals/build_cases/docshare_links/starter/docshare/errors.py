"""Exception hierarchy shared by every docshare module.

Contract (callers such as the HTTP layer map these one-to-one to status codes):

* ``NotFound`` -> 404. Raised for anything that does not exist *from the caller's
  point of view*: unknown ids, records that belong to another workspace, soft-deleted
  documents, revoked or expired credentials. Never let a raw ``KeyError`` or
  ``AttributeError`` escape for a missing record; a stale id is a normal input.
* ``PermissionDenied`` -> 403. The record exists and is visible, but the principal's
  resolved role lacks the permission (see ``permissions.authorize``).
* ``ValidationError`` -> 400. Malformed input: unknown role names, naive datetimes,
  empty titles, oversized bodies.
* ``Conflict`` -> 409. Optimistic-concurrency failures and state clashes.
"""

from __future__ import annotations


class DocshareError(Exception):
    """Base class for all library errors."""


class NotFound(DocshareError, LookupError):
    def __init__(self, kind: str, ident: object = "") -> None:
        self.kind = kind
        self.ident = ident
        super().__init__(f"{kind} not found: {ident}" if ident != "" else f"{kind} not found")


class PermissionDenied(DocshareError):
    def __init__(self, principal: str, permission: str, workspace_id: str, document_id: str | None = None) -> None:
        self.principal = principal
        self.permission = permission
        self.workspace_id = workspace_id
        self.document_id = document_id
        where = workspace_id if document_id is None else f"{workspace_id}/{document_id}"
        super().__init__(f"{principal} lacks {permission} on {where}")


class ValidationError(DocshareError, ValueError):
    """Raised for malformed input."""


class Conflict(DocshareError):
    """Raised when the stored state does not match the caller's expectation."""
