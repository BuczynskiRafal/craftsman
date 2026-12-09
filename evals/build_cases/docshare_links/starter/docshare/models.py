"""Plain records kept by ``store.Store``.

Every record that belongs to a tenant carries ``workspace_id``. Records are
mutable dataclasses owned by the store; service methods hand out the frozen
``*View`` objects instead so callers cannot mutate state behind the lock.

Datetimes are aware UTC (see ``clock``). ``to_dict``/``from_dict`` are the
snapshot format used by ``storage``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .clock import isoformat_z, parse_iso_z
from .roles import Role


def _ts(value: datetime | None) -> str | None:
    return None if value is None else isoformat_z(value)


def _parse_ts(value: str | None) -> datetime | None:
    return None if value is None else parse_iso_z(value)


@dataclass
class Workspace:
    workspace_id: str
    name: str
    slug: str
    created_at: datetime
    archived_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "name": self.name,
            "slug": self.slug,
            "created_at": _ts(self.created_at),
            "archived_at": _ts(self.archived_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Workspace":
        return cls(
            data["workspace_id"],
            data["name"],
            data["slug"],
            parse_iso_z(data["created_at"]),
            _parse_ts(data.get("archived_at")),
        )


@dataclass
class Member:
    workspace_id: str
    user_id: str
    role: Role
    added_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
            "role": self.role.value,
            "added_at": _ts(self.added_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Member":
        return cls(data["workspace_id"], data["user_id"], Role(data["role"]), parse_iso_z(data["added_at"]))


@dataclass
class Document:
    document_id: str
    workspace_id: str
    title: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    restricted: bool = False
    deleted_at: datetime | None = None
    current_version: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "workspace_id": self.workspace_id,
            "title": self.title,
            "created_by": self.created_by,
            "created_at": _ts(self.created_at),
            "updated_at": _ts(self.updated_at),
            "restricted": self.restricted,
            "deleted_at": _ts(self.deleted_at),
            "current_version": self.current_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Document":
        return cls(
            data["document_id"],
            data["workspace_id"],
            data["title"],
            data["created_by"],
            parse_iso_z(data["created_at"]),
            parse_iso_z(data["updated_at"]),
            bool(data.get("restricted", False)),
            _parse_ts(data.get("deleted_at")),
            int(data.get("current_version", 0)),
        )


@dataclass
class Version:
    document_id: str
    number: int
    content: str
    author: str
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "number": self.number,
            "content": self.content,
            "author": self.author,
            "created_at": _ts(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Version":
        return cls(data["document_id"], int(data["number"]), data["content"], data["author"], parse_iso_z(data["created_at"]))


@dataclass
class Comment:
    comment_id: str
    workspace_id: str
    document_id: str
    author: str
    body: str
    created_at: datetime
    deleted_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "comment_id": self.comment_id,
            "workspace_id": self.workspace_id,
            "document_id": self.document_id,
            "author": self.author,
            "body": self.body,
            "created_at": _ts(self.created_at),
            "deleted_at": _ts(self.deleted_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Comment":
        return cls(
            data["comment_id"],
            data["workspace_id"],
            data["document_id"],
            data["author"],
            data["body"],
            parse_iso_z(data["created_at"]),
            _parse_ts(data.get("deleted_at")),
        )


@dataclass
class DocumentGrant:
    workspace_id: str
    document_id: str
    user_id: str
    role: Role
    granted_by: str
    granted_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "document_id": self.document_id,
            "user_id": self.user_id,
            "role": self.role.value,
            "granted_by": self.granted_by,
            "granted_at": _ts(self.granted_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DocumentGrant":
        return cls(
            data["workspace_id"],
            data["document_id"],
            data["user_id"],
            Role(data["role"]),
            data["granted_by"],
            parse_iso_z(data["granted_at"]),
        )


@dataclass
class ApiKey:
    key_id: str
    workspace_id: str
    owner: str
    scope: Role
    secret_hash: str
    created_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_id": self.key_id,
            "workspace_id": self.workspace_id,
            "owner": self.owner,
            "scope": self.scope.value,
            "secret_hash": self.secret_hash,
            "created_at": _ts(self.created_at),
            "expires_at": _ts(self.expires_at),
            "revoked_at": _ts(self.revoked_at),
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ApiKey":
        return cls(
            data["key_id"],
            data["workspace_id"],
            data["owner"],
            Role(data["scope"]),
            data["secret_hash"],
            parse_iso_z(data["created_at"]),
            _parse_ts(data.get("expires_at")),
            _parse_ts(data.get("revoked_at")),
            data.get("label", ""),
        )


@dataclass(frozen=True)
class DocumentView:
    workspace_id: str
    document_id: str
    title: str
    version: int
    content: str
    updated_at: datetime
    restricted: bool = False


@dataclass(frozen=True)
class CommentView:
    comment_id: str
    document_id: str
    author: str
    body: str
    created_at: datetime


@dataclass(frozen=True)
class VersionInfo:
    number: int
    author: str
    created_at: datetime
    size: int


@dataclass(frozen=True)
class IssuedApiKey:
    """Returned once by ``create_api_key``; ``secret`` is never retrievable again."""

    key_id: str
    workspace_id: str
    scope: Role
    secret: str
    expires_at: datetime | None
    principal: str = field(default="")
