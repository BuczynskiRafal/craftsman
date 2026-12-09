"""Account handlers."""

from __future__ import annotations

from .. import audit, auth, quota, serializers, users, validation, workspaces
from ..errors import BadRequest
from . import common


def login(app, request):
    data = common.body(request)
    email = validation.clean_email(data.get("email"))
    password = data.get("password")
    if not isinstance(password, str) or not password:
        raise BadRequest("password is required", field="password")
    token = auth.login(app.conn, app.clock, email, password, ttl=app.config.session_ttl)
    return common.ok({"token": token})


def logout(app, request):
    common.require_user(app, request)
    auth.logout(app.conn, common.bearer_token(request))
    return common.no_content()


def me(app, request):
    user = common.require_user(app, request)
    return common.ok(
        {
            **serializers.user_private(user),
            "storage": quota.usage(app.conn, user, app.config.user_quota_bytes),
            "workspaces": [
                serializers.workspace(ws, role) for ws, role in workspaces.workspaces_for_user(app.conn, user.id)
            ],
        }
    )


def list_users(app, request):
    common.require_admin(app, request)
    return common.ok({"items": [serializers.user_public(u) for u in users.list_users(app.conn)]})


def create_user(app, request):
    admin = common.require_admin(app, request)
    data = common.body(request)
    email = validation.clean_email(data.get("email"))
    name = validation.clean_name(data.get("name"))
    password = data.get("password")
    if not isinstance(password, str) or len(password) < 8:
        raise BadRequest("password must have at least 8 characters", field="password")
    user = users.create_user(
        app.conn, app.clock, email, name, password,
        is_admin=bool(data.get("is_admin")), iterations=app.config.password_iterations,
    )
    audit.record(app.conn, app.clock, admin.id, "user.create", "user", user.id, {"email": email})
    return common.created(serializers.user_private(user))
