"""Response bodies for models. Never serialize password hashes or raw rows."""

from __future__ import annotations

from . import permissions, textutil


def user_public(user) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email}


def user_private(user) -> dict:
    return {**user_public(user), "is_admin": bool(user.is_admin), "created_at": user.created_at}


def document_summary(document, tags: list[str] | None = None) -> dict:
    data = {
        "id": document.id,
        "workspace_id": document.workspace_id,
        "slug": document.slug,
        "title": document.title,
        "owner_id": document.owner_id,
        "visibility": document.visibility,
        "version": document.version,
        "updated_at": document.updated_at,
    }
    if tags is not None:
        data["tags"] = list(tags)
    if document.deleted_at is not None:
        data["deleted_at"] = document.deleted_at
    return data


def document_full(document, tags: list[str], level: int) -> dict:
    return {
        **document_summary(document, tags),
        "body": document.body,
        "created_at": document.created_at,
        "access": permissions.level_name(level),
    }


def search_hit(document, terms: list[str]) -> dict:
    return {**document_summary(document), "snippet": textutil.snippet(document.body, terms[0] if terms else "")}


def revision(rev, *, with_body: bool = False) -> dict:
    data = {"version": rev.version, "title": rev.title, "author_id": rev.author_id, "created_at": rev.created_at}
    if with_body:
        data["body"] = rev.body
    return data


def grant(item) -> dict:
    return {
        "user_id": item.user_id,
        "level": permissions.level_name(item.level),
        "granted_by": item.granted_by,
        "created_at": item.created_at,
    }


def attachment(item) -> dict:
    return {
        "id": item.id,
        "workspace_id": item.workspace_id,
        "document_id": item.document_id,
        "filename": item.filename,
        "content_type": item.content_type,
        "size": item.size,
        "uploader_id": item.uploader_id,
        "created_at": item.created_at,
    }


def audit_entry(entry) -> dict:
    return {
        "id": entry.id,
        "workspace_id": entry.workspace_id,
        "actor_id": entry.actor_id,
        "action": entry.action,
        "target": f"{entry.target_type}:{entry.target_id}",
        "details": entry.details_dict(),
        "created_at": entry.created_at,
    }


def workspace(item, role: str, settings: dict | None = None) -> dict:
    data = {"id": item.id, "slug": item.slug, "name": item.name, "role": role, "created_at": item.created_at}
    if settings is not None:
        data["settings"] = dict(settings)
    return data


def membership(item, user) -> dict:
    return {**user_public(user), "role": item.role, "member_since": item.created_at}
