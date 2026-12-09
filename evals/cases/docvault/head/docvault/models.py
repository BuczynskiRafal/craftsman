"""Row types.

Every model is a frozen dataclass whose field names are exactly the column names of its table, so
``from_row`` can build it from a ``sqlite3.Row`` by name. Repositories return models, never rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from typing import Optional


def _from_row(cls, row):
    return cls(**{f.name: row[f.name] for f in fields(cls)})


@dataclass(frozen=True)
class Workspace:
    id: int
    slug: str
    name: str
    settings: str
    created_at: str

    @classmethod
    def from_row(cls, row) -> "Workspace":
        return _from_row(cls, row)

    def settings_dict(self) -> dict:
        return json.loads(self.settings) if self.settings else {}


@dataclass(frozen=True)
class Membership:
    workspace_id: int
    user_id: int
    role: str
    created_at: str

    @classmethod
    def from_row(cls, row) -> "Membership":
        return _from_row(cls, row)


@dataclass(frozen=True)
class User:
    id: int
    email: str
    name: str
    password_hash: str
    is_admin: int
    disabled: int
    created_at: str

    @classmethod
    def from_row(cls, row) -> "User":
        return _from_row(cls, row)


@dataclass(frozen=True)
class Document:
    id: int
    workspace_id: int
    slug: str
    title: str
    body: str
    owner_id: int
    visibility: str
    version: int
    created_at: str
    updated_at: str
    deleted_at: Optional[str]

    @classmethod
    def from_row(cls, row) -> "Document":
        return _from_row(cls, row)

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


@dataclass(frozen=True)
class Revision:
    id: int
    document_id: int
    version: int
    title: str
    body: str
    author_id: int
    created_at: str

    @classmethod
    def from_row(cls, row) -> "Revision":
        return _from_row(cls, row)


@dataclass(frozen=True)
class Grant:
    workspace_id: int
    document_id: int
    user_id: int
    level: int
    granted_by: int
    created_at: str

    @classmethod
    def from_row(cls, row) -> "Grant":
        return _from_row(cls, row)


@dataclass(frozen=True)
class Attachment:
    id: int
    workspace_id: int
    document_id: int
    uploader_id: int
    filename: str
    content_type: str
    size: int
    blob_key: str
    created_at: str
    deleted_at: Optional[str]

    @classmethod
    def from_row(cls, row) -> "Attachment":
        return _from_row(cls, row)


@dataclass(frozen=True)
class AuditEntry:
    id: int
    workspace_id: Optional[int]
    actor_id: Optional[int]
    action: str
    target_type: str
    target_id: str
    details: Optional[str]
    created_at: str

    @classmethod
    def from_row(cls, row) -> "AuditEntry":
        return _from_row(cls, row)

    def details_dict(self) -> dict:
        return json.loads(self.details) if self.details else {}
