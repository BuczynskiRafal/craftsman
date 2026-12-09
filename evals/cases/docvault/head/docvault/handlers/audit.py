"""Audit log handlers: the whole log for administrators, one workspace's log for its admins."""

from __future__ import annotations

from .. import audit, roles, serializers
from . import common


def _filters(request) -> dict:
    actor = common.query(request, "actor")
    return {
        "actor_id": int(actor) if actor is not None and str(actor).isdigit() else None,
        "action": common.query(request, "action"),
        "since": common.query(request, "since"),
        "limit": common.query_int(request, "limit", 100, minimum=1, maximum=1000),
    }


def list_entries(app, request):
    common.require_admin(app, request)
    entries = audit.list_entries(app.conn, **_filters(request))
    return common.ok({"items": [serializers.audit_entry(e) for e in entries]})


def list_workspace_entries(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    entries = audit.list_entries(app.conn, workspace_id=ctx.workspace.id, **_filters(request))
    return common.ok({"items": [serializers.audit_entry(e) for e in entries]})
