"""Workspace handlers: workspaces, their settings and their members."""

from __future__ import annotations

from .. import audit, memberships, roles, serializers, users, validation, workspaces
from ..errors import BadRequest, Forbidden, NotFound
from . import common


def create_workspace(app, request):
    user = common.require_user(app, request)
    data = common.body(request)
    slug = validation.clean_slug(data.get("slug"))
    name = validation.clean_name(data.get("name"))
    workspace = workspaces.create_workspace(app.conn, app.clock, slug, name, user.id)
    app.cache.invalidate(memberships.role_key(workspace.id, user.id))
    audit.record(
        app.conn, app.clock, user.id, "workspace.create", "workspace", workspace.id, {"slug": slug},
        workspace_id=workspace.id,
    )
    return common.created(serializers.workspace(workspace, roles.OWNER_ROLE, workspaces.effective_settings(workspace)))


def list_my_workspaces(app, request):
    user = common.require_user(app, request)
    items = workspaces.workspaces_for_user(app.conn, user.id)
    return common.ok({"items": [serializers.workspace(ws, role) for ws, role in items]})


def get_workspace(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    return common.ok(serializers.workspace(ctx.workspace, ctx.role, common.settings(app, ctx)))


def rename_workspace(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    name = validation.clean_name(common.body(request).get("name"))
    renamed = workspaces.rename_workspace(app.conn, ctx.workspace.id, name)
    audit.record(
        app.conn, app.clock, ctx.user.id, "workspace.rename", "workspace", renamed.id, {"name": name},
        workspace_id=renamed.id,
    )
    return common.ok(serializers.workspace(renamed, ctx.role))


def get_settings(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    return common.ok({"settings": common.settings(app, ctx)})


def update_settings(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    changes = workspaces.validate_settings(common.body(request).get("settings"))
    updated = workspaces.update_settings(app.conn, ctx.workspace.id, changes)
    app.cache.invalidate(workspaces.settings_key(ctx.workspace.id))
    audit.record(
        app.conn, app.clock, ctx.user.id, "workspace.settings", "workspace", ctx.workspace.id,
        {"changed": sorted(changes)},
        workspace_id=ctx.workspace.id,
    )
    return common.ok({"settings": updated})


def list_members(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    role = common.query(request, "role")
    if role is not None:
        role = roles.clean_role(role)
    items = memberships.list_members(app.conn, ctx.workspace.id, role=role)
    people = users.users_by_ids(app.conn, [m.user_id for m in items])
    return common.ok({"items": [serializers.membership(m, people[m.user_id]) for m in items]})


def _check_can_assign(ctx, role: str) -> None:
    """Admins manage members up to admin; only owners hand out or take away ownership."""
    if role == roles.OWNER_ROLE and ctx.role != roles.OWNER_ROLE:
        raise Forbidden("only owners can manage owners")


def _target_membership(app, ctx, user_id: int):
    membership = memberships.get_membership(app.conn, ctx.workspace.id, user_id)
    if membership is None:
        raise NotFound(f"user {user_id} is not a member of this workspace")
    return membership


def _keep_an_owner(app, ctx, membership, new_role: str | None) -> None:
    if membership.role == roles.OWNER_ROLE and new_role != roles.OWNER_ROLE:
        if memberships.count_role(app.conn, ctx.workspace.id, roles.OWNER_ROLE) <= 1:
            raise BadRequest("a workspace needs at least one owner")


def add_member(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    data = common.body(request)
    role = roles.clean_role(data.get("role", roles.EDITOR))
    _check_can_assign(ctx, role)
    if data.get("email") is not None:
        try:
            target = users.find_by_email(app.conn, validation.clean_email(data["email"]))
        except NotFound:
            raise BadRequest("no user with that email", field="email") from None
    else:
        try:
            target = users.get_user(app.conn, validation.require_int(data.get("user_id"), "user_id", minimum=1))
        except NotFound:
            raise BadRequest("no such user", field="user_id") from None
    membership = memberships.add_member(app.conn, app.cache, app.clock, ctx.workspace.id, target.id, role)
    audit.record(
        app.conn, app.clock, ctx.user.id, "member.add", "user", target.id, {"role": role},
        workspace_id=ctx.workspace.id,
    )
    return common.created(serializers.membership(membership, target))


def change_role(app, request, workspace, user_id):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    role = roles.clean_role(common.body(request).get("role"))
    membership = _target_membership(app, ctx, user_id)
    _check_can_assign(ctx, role)
    _keep_an_owner(app, ctx, membership, role)
    updated = memberships.set_role(app.conn, app.cache, ctx.workspace.id, user_id, role)
    audit.record(
        app.conn, app.clock, ctx.user.id, "member.role", "user", user_id,
        {"from": membership.role, "to": role},
        workspace_id=ctx.workspace.id,
    )
    return common.ok(serializers.membership(updated, users.get_user(app.conn, user_id)))


def remove_member(app, request, workspace, user_id):
    leaving = False
    ctx = common.require_member(app, request, workspace)
    if user_id == ctx.user.id:
        leaving = True
    elif not roles.at_least(ctx.role, roles.ADMIN):
        raise Forbidden("the admin role is required")
    membership = _target_membership(app, ctx, user_id)
    if not leaving:
        _check_can_assign(ctx, membership.role)
    _keep_an_owner(app, ctx, membership, None)
    memberships.remove_member(app.conn, app.cache, ctx.workspace.id, user_id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "member.leave" if leaving else "member.remove", "user", user_id,
        {"role": membership.role},
        workspace_id=ctx.workspace.id,
    )
    return common.no_content()
