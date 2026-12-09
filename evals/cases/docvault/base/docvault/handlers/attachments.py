"""Attachment handlers: upload, download, list, delete, export."""

from __future__ import annotations

import base64
import binascii

from .. import attachments, audit, export, quota, serializers, validation
from ..errors import BadRequest, QuotaExceeded
from ..permissions import READ, WRITE
from . import common


def list_attachments(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, READ)
    items = attachments.list_for_document(app.conn, document.id)
    return common.ok({"items": [serializers.attachment(a) for a in items]})


def _decode(data: dict) -> bytes:
    raw = data.get("content_base64")
    if not isinstance(raw, str):
        raise BadRequest("content_base64 is required", field="content_base64")
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise BadRequest("content_base64 is not valid base64", field="content_base64") from None


def upload(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, WRITE)
    data = common.body(request)
    filename = validation.clean_filename(data.get("filename"))
    content_type = validation.clean_content_type(data.get("content_type"))
    content = _decode(data)
    if len(content) > app.config.max_upload_bytes:
        raise QuotaExceeded(f"uploads are limited to {app.config.max_upload_bytes} bytes")
    quota.check_user_quota(app.conn, user, len(content), app.config.user_quota_bytes)
    item = attachments.add_attachment(
        app.conn, app.store, app.clock, document.id, user.id, filename, content, content_type
    )
    audit.record(
        app.conn, app.clock, user.id, "attachment.add", "attachment", item.id,
        {"document_id": document.id, "size": item.size},
    )
    return common.created(serializers.attachment(item))


def download(app, request, attachment_id):
    user = common.require_user(app, request)
    item = attachments.get_attachment(app.conn, attachment_id)
    common.load_document(app, user, item.document_id, READ)
    content = attachments.read_data(app.store, item)
    return common.ok(
        {
            **serializers.attachment(item),
            "content_base64": base64.b64encode(content).decode("ascii"),
        }
    )


def delete(app, request, attachment_id):
    user = common.require_user(app, request)
    item = attachments.get_attachment(app.conn, attachment_id)
    common.load_document(app, user, item.document_id, WRITE)
    attachments.delete_attachment(app.conn, app.clock, item.id)
    audit.record(app.conn, app.clock, user.id, "attachment.delete", "attachment", item.id)
    return common.no_content()


def export_document(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, READ)
    result = export.export_document(
        app.conn, app.store, document, app.config.export_root, max_bytes=app.config.max_export_bytes
    )
    audit.record(
        app.conn, app.clock, user.id, "document.export", "document", document.id,
        {"files": result["count"], "bytes": result["bytes"]},
    )
    return common.created(result)
