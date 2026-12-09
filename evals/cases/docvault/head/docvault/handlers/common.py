"""Helpers every handler uses."""

from __future__ import annotations

from typing import NamedTuple

from .. import access, auth, documents, memberships, roles, validation, workspaces
from ..errors import BadRequest, Forbidden, NotFound
from ..models import User, Workspace


class Context(NamedTuple):
    """Who is acting, in which workspace, with which role."""

    user: User
    workspace: Workspace
    role: str


def ok(data=None, status: int = 200) -> dict:
    return {"status": status, "body": data}


def created(data) -> dict:
    return ok(data, 201)


def no_content() -> dict:
    return {"status": 204, "body": None}


def bearer_token(request: dict) -> str:
    headers = {str(k).lower(): v for k, v in (request.get("headers") or {}).items()}
    value = str(headers.get("authorization", ""))
    scheme, _, token = value.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def require_user(app, request: dict):
    """The authenticated user of the request; Unauthorized otherwise."""
    return auth.authenticate(app.conn, app.clock, bearer_token(request))


def require_admin(app, request: dict):
    user = require_user(app, request)
    if not user.is_admin:
        raise Forbidden("administrators only")
    return user


def require_member(app, request: dict, workspace_slug: str, minimum: str = roles.VIEWER) -> Context:
    """Authenticate and check that the user is a member of the workspace with at least ``minimum``.

    A workspace the user is not a member of is reported as not found, like a missing one.
    """
    user = require_user(app, request)
    workspace = workspaces.get_by_slug(app.conn, workspace_slug)
    role = memberships.get_role(app.conn, app.cache, workspace.id, user.id)
    if role == memberships.NOT_A_MEMBER:
        raise NotFound(f"no workspace {workspace_slug!r}")
    if not roles.at_least(role, minimum):
        raise Forbidden(f"the {minimum} role is required")
    return Context(user, workspace, role)


def settings(app, ctx: Context) -> dict:
    """The effective settings of the request's workspace."""
    return workspaces.cached_settings(app.conn, app.cache, ctx.workspace.id)


def body(request: dict) -> dict:
    data = request.get("body")
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise BadRequest("request body must be a JSON object")
    return data


def query(request: dict, name: str, default=None):
    value = (request.get("query") or {}).get(name)
    return default if value in (None, "") else value


def query_int(request: dict, name: str, default: int, *, minimum: int = 0, maximum: int = 1000) -> int:
    value = query(request, name)
    if value is None:
        return default
    return validation.require_int(value, name, minimum=minimum, maximum=maximum)


def page(request: dict, *, default_limit: int = 20, max_limit: int = 100) -> tuple[int, int]:
    limit = query_int(request, "limit", default_limit, minimum=1, maximum=max_limit)
    offset = query_int(request, "offset", 0, minimum=0, maximum=1_000_000)
    return limit, offset


def load_document(app, ctx: Context, document_id: int, needed: int, *, include_deleted: bool = False):
    """The document of the context's workspace, after checking that the user has at least ``needed``."""
    document = documents.get_document(app.conn, ctx.workspace.id, document_id, include_deleted=include_deleted)
    access.require(app.conn, app.cache, ctx.user.id, document, needed)
    return document
