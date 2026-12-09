"""Access checks for documents.

The effective level of a user on a document is the highest of

* :data:`~docvault.permissions.OWNER` for the document's owner,
* the level returned by :func:`docvault.permissions.granted_level`,
* :data:`~docvault.permissions.READ` when the document's visibility is ``shared``.

It is computed once and cached under :func:`permission_key` for the cache's TTL, because every
document request needs it. Code that changes any input of the computation must invalidate the
cached levels it affects: :func:`invalidate_document` after a grant, revoke or visibility change,
:func:`invalidate_user` after a change that affects every document of one user.
"""

from __future__ import annotations

import sqlite3

from . import permissions
from .errors import Forbidden, NotFound
from .permissions import NONE, OWNER, READ

SHARED = "shared"
PREFIX = "perm:"


def permission_key(user_id: int, document_id: int) -> str:
    return f"{PREFIX}{user_id}:{document_id}"


def effective_level(conn: sqlite3.Connection, cache, user_id: int, document) -> int:
    key = permission_key(user_id, document.id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    level = _compute_level(conn, user_id, document)
    cache.set(key, level)
    return level


def _compute_level(conn: sqlite3.Connection, user_id: int, document) -> int:
    if document.owner_id == user_id:
        return OWNER
    level = permissions.granted_level(conn, user_id, document.id)
    if document.visibility == SHARED:
        level = max(level, READ)
    return level


def can(conn: sqlite3.Connection, cache, user_id: int, document, needed: int) -> bool:
    return effective_level(conn, cache, user_id, document) >= needed


def require(conn: sqlite3.Connection, cache, user_id: int, document, needed: int) -> int:
    """Raise unless the user has at least ``needed``; return the effective level.

    A user who cannot even read the document gets NotFound, so document ids cannot be probed.
    """
    level = effective_level(conn, cache, user_id, document)
    if level == NONE:
        raise NotFound(f"no document {document.id}")
    if level < needed:
        raise Forbidden(f"{permissions.level_name(needed)} access to document {document.id} required")
    return level


def filter_readable(conn: sqlite3.Connection, cache, user_id: int, documents: list) -> list:
    """The documents of ``documents`` the user can read, in the same order."""
    return [d for d in documents if effective_level(conn, cache, user_id, d) >= READ]


def invalidate_document(cache, document_id: int) -> int:
    suffix = f":{document_id}"
    return cache.invalidate_where(lambda key: key.startswith(PREFIX) and key.endswith(suffix))


def invalidate_user(cache, user_id: int) -> int:
    return cache.invalidate_prefix(f"{PREFIX}{user_id}:")
