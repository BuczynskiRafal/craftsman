"""Audit log handler (administrators only)."""

from __future__ import annotations

from .. import audit, serializers
from . import common


def list_entries(app, request):
    common.require_admin(app, request)
    limit = common.query_int(request, "limit", 100, minimum=1, maximum=1000)
    actor = common.query(request, "actor")
    entries = audit.list_entries(
        app.conn,
        actor_id=int(actor) if actor is not None and str(actor).isdigit() else None,
        action=common.query(request, "action"),
        since=common.query(request, "since"),
        limit=limit,
    )
    return common.ok({"items": [serializers.audit_entry(e) for e in entries]})
