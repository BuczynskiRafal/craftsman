"""Workspaces: the tenants of docvault.

Every document, tag, grant, attachment and audit entry belongs to exactly one workspace, and users
work in a workspace through a membership (see :mod:`docvault.memberships`). Workspace settings are
a JSON object stored on the workspace row; :data:`DEFAULT_SETTINGS` lists every setting and its
default, and stored values override the defaults.
"""

from __future__ import annotations

import json
import sqlite3

from . import db, roles, search
from .errors import BadRequest, Conflict, NotFound
from .models import Workspace

COLUMNS = "id, slug, name, settings, created_at"

DEFAULT_SETTINGS = {
    "default_visibility": "private",
    "allow_export": True,
    "export_limit_mb": None,
    "storage_limit_mb": None,
    "search_sort": "updated",
    "search_order": "desc",
}

SETTING_CHOICES = {
    "default_visibility": ("private", "workspace"),
    "search_sort": tuple(search.SORT_COLUMNS),
    "search_order": ("asc", "desc"),
}
LIMIT_SETTINGS = ("export_limit_mb", "storage_limit_mb")


def settings_key(workspace_id: int) -> str:
    return f"ws:{workspace_id}:settings"


def create_workspace(conn: sqlite3.Connection, clock, slug: str, name: str, owner_id: int) -> Workspace:
    """Create a workspace with ``owner_id`` as its first owner; ``slug`` must be cleaned."""
    with db.transaction(conn):
        if db.fetch_one(conn, "SELECT 1 FROM workspaces WHERE slug = ?", (slug,)):
            raise Conflict(f"workspace {slug!r} exists", field="slug")
        now = clock.iso()
        workspace_id = db.insert(
            conn, "workspaces", {"slug": slug, "name": name, "settings": "{}", "created_at": now}
        )
        db.insert(
            conn,
            "memberships",
            {"workspace_id": workspace_id, "user_id": owner_id, "role": roles.OWNER_ROLE, "created_at": now},
        )
    return get_workspace(conn, workspace_id)


def get_workspace(conn: sqlite3.Connection, workspace_id: int) -> Workspace:
    row = db.fetch_one(conn, f"SELECT {COLUMNS} FROM workspaces WHERE id = ?", (workspace_id,))
    if row is None:
        raise NotFound(f"no workspace {workspace_id}")
    return Workspace.from_row(row)


def get_by_slug(conn: sqlite3.Connection, slug: str) -> Workspace:
    row = db.fetch_one(conn, f"SELECT {COLUMNS} FROM workspaces WHERE slug = ?", (slug.lower(),))
    if row is None:
        raise NotFound(f"no workspace {slug!r}")
    return Workspace.from_row(row)


def workspaces_for_user(conn: sqlite3.Connection, user_id: int) -> list[tuple[Workspace, str]]:
    """The workspaces ``user_id`` is a member of, with its role, by slug."""
    rows = db.fetch_all(
        conn,
        "SELECT w.id, w.slug, w.name, w.settings, w.created_at, m.role FROM workspaces w"
        " JOIN memberships m ON m.workspace_id = w.id WHERE m.user_id = ? ORDER BY w.slug",
        (user_id,),
    )
    return [(Workspace.from_row(r), r["role"]) for r in rows]


def rename_workspace(conn: sqlite3.Connection, workspace_id: int, name: str) -> Workspace:
    get_workspace(conn, workspace_id)
    conn.execute("UPDATE workspaces SET name = ? WHERE id = ?", (name, workspace_id))
    return get_workspace(conn, workspace_id)


def effective_settings(workspace: Workspace) -> dict:
    """Defaults overridden by the stored settings of ``workspace``."""
    stored = workspace.settings_dict()
    return {name: stored.get(name, default) for name, default in DEFAULT_SETTINGS.items()}


def cached_settings(conn: sqlite3.Connection, cache, workspace_id: int) -> dict:
    """:func:`effective_settings`, cached under :func:`settings_key`; returns a fresh dict."""
    key = settings_key(workspace_id)
    cached = cache.get(key)
    if cached is None:
        cached = json.dumps(effective_settings(get_workspace(conn, workspace_id)), sort_keys=True)
        cache.set(key, cached)
    return json.loads(cached)


def validate_settings(changes) -> dict:
    """The cleaned subset of ``changes``; BadRequest for unknown names or bad values."""
    if not isinstance(changes, dict) or not changes:
        raise BadRequest("settings must be a non-empty object", field="settings")
    cleaned = {}
    for name, value in changes.items():
        if name not in DEFAULT_SETTINGS:
            raise BadRequest(f"unknown setting {name!r}", field=name)
        if name in SETTING_CHOICES:
            if value not in SETTING_CHOICES[name]:
                raise BadRequest(f"{name} must be one of {', '.join(SETTING_CHOICES[name])}", field=name)
        elif name in LIMIT_SETTINGS:
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
                raise BadRequest(f"{name} must be a positive integer or null", field=name)
        elif not isinstance(value, bool):
            raise BadRequest(f"{name} must be true or false", field=name)
        cleaned[name] = value
    return cleaned


def update_settings(conn: sqlite3.Connection, workspace_id: int, changes: dict) -> dict:
    """Merge cleaned ``changes`` into the stored settings; return the effective settings.

    The caller invalidates :func:`settings_key`.
    """
    with db.transaction(conn):
        workspace = get_workspace(conn, workspace_id)
        stored = workspace.settings_dict()
        stored.update(changes)
        conn.execute(
            "UPDATE workspaces SET settings = ? WHERE id = ?", (json.dumps(stored, sort_keys=True), workspace_id)
        )
    return effective_settings(get_workspace(conn, workspace_id))
