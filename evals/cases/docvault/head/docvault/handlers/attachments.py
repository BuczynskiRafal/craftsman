"""Attachment handlers: upload, download, list, delete, export."""

from __future__ import annotations

import base64
import binascii

from .. import attachments, audit, export, quota, roles, serializers, validation
from ..config import MB
from ..errors import BadRequest, Forbidden, QuotaExceeded
from ..permissions import READ, WRITE
from . import common


def list_attachments(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, READ)
    items = attachments.list_for_document(app.conn, ctx.workspace.id, document.id)
    return common.ok({"items": [serializers.attachment(a) for a in items]})


def _decode(data: dict) -> bytes:
    raw = data.get("content_base64")
    if not isinstance(raw, str):
        raise BadRequest("content_base64 is required", field="content_base64")
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise BadRequest("content_base64 is not valid base64", field="content_base64") from None


def _check_workspace_storage(app, ctx, incoming: int) -> None:
    limit_mb = common.settings(app, ctx)["storage_limit_mb"]
    if limit_mb is None:
        return
    used = attachments.total_bytes(app.conn, workspace_id=ctx.workspace.id)
    if used + incoming > limit_mb * MB:
        raise QuotaExceeded(
            f"the workspace storage limit of {limit_mb} MB is reached", used=used, limit=limit_mb * MB
        )


def upload(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace, roles.EDITOR)
    document = common.load_document(app, ctx, document_id, WRITE)
    data = common.body(request)
    filename = validation.clean_filename(data.get("filename"))
    content_type = validation.clean_content_type(data.get("content_type"))
    content = _decode(data)
    if len(content) > app.config.max_upload_bytes:
        raise QuotaExceeded(f"uploads are limited to {app.config.max_upload_bytes} bytes")
    _check_workspace_storage(app, ctx, len(content))
    quota.check_user_quota(app.conn, ctx.user, len(content), app.config.user_quota_bytes)
    item = attachments.add_attachment(
        app.conn, app.store, app.clock, ctx.workspace.id, document.id, ctx.user.id, filename, content, content_type
    )
    audit.record(
        app.conn, app.clock, ctx.user.id, "attachment.add", "attachment", item.id,
        {"document_id": document.id, "size": item.size},
        workspace_id=ctx.workspace.id,
    )
    return common.created(serializers.attachment(item))


def download(app, request, workspace, attachment_id):
    ctx = common.require_member(app, request, workspace)
    item = attachments.get_attachment(app.conn, ctx.workspace.id, attachment_id)
    common.load_document(app, ctx, item.document_id, READ)
    content = attachments.read_data(app.store, item)
    return common.ok(
        {
            **serializers.attachment(item),
            "content_base64": base64.b64encode(content).decode("ascii"),
        }
    )


def delete(app, request, workspace, attachment_id):
    ctx = common.require_member(app, request, workspace)
    item = attachments.get_attachment(app.conn, ctx.workspace.id, attachment_id)
    common.load_document(app, ctx, item.document_id, WRITE)
    attachments.delete_attachment(app.conn, app.clock, ctx.workspace.id, item.id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "attachment.delete", "attachment", item.id,
        workspace_id=ctx.workspace.id,
    )
    return common.no_content()


def _export_limit(app, settings: dict) -> int | None:
    """The smaller of the configured export limit and the workspace's, in bytes."""
    limits = [app.config.max_export_bytes]
    if settings["export_limit_mb"] is not None:
        limits.append(settings["export_limit_mb"] * MB)
    limits = [limit for limit in limits if limit is not None]
    return min(limits) if limits else None


def export_document(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    settings = common.settings(app, ctx)
    if not settings["allow_export"]:
        raise Forbidden("exports are disabled in this workspace")
    document = common.load_document(app, ctx, document_id, READ)
    result = export.export_document(
        app.conn, app.store, document, app.config.export_root, max_bytes=_export_limit(app, settings)
    )
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.export", "document", document.id,
        {"files": result["count"], "bytes": result["bytes"]},
        workspace_id=ctx.workspace.id,
    )
    return common.created(result)


def export_workspace(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.ADMIN)
    settings = common.settings(app, ctx)
    if not settings["allow_export"]:
        raise Forbidden("exports are disabled in this workspace")
    result = export.export_workspace(
        app.conn, app.store, ctx.workspace, app.config.export_root, max_bytes=_export_limit(app, settings)
    )
    audit.record(
        app.conn, app.clock, ctx.user.id, "workspace.export", "workspace", ctx.workspace.id,
        {"files": result["count"], "bytes": result["bytes"]},
        workspace_id=ctx.workspace.id,
    )
    return common.created(result)
