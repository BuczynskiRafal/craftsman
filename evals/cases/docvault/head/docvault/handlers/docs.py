"""Document handlers: CRUD, revisions, tags and grants."""

from __future__ import annotations

from .. import access, audit, documents, memberships, permissions, roles, serializers, tags, validation, versions
from ..errors import BadRequest, NotFound
from ..permissions import OWNER, READ, WRITE
from . import common


def list_documents(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    limit, offset = common.page(request)
    mine = common.query(request, "mine") == "1"
    candidates = documents.list_documents(
        app.conn, ctx.workspace.id, owner_id=ctx.user.id if mine else None, limit=limit + offset + 200, offset=0
    )
    readable = access.filter_readable(app.conn, app.cache, ctx.user.id, candidates)[offset : offset + limit]
    tag_map = tags.tags_for_documents(app.conn, [d.id for d in readable])
    return common.ok({"items": [serializers.document_summary(d, tag_map[d.id]) for d in readable]})


def create_document(app, request, workspace):
    ctx = common.require_member(app, request, workspace, roles.EDITOR)
    data = common.body(request)
    title = validation.clean_title(data.get("title"))
    body = validation.clean_body(data.get("body"))
    if data.get("visibility") is None:
        visibility = common.settings(app, ctx)["default_visibility"]
    else:
        visibility = validation.clean_visibility(data["visibility"])
    tag_list = validation.clean_tags(data.get("tags", []))
    document = documents.create_document(app.conn, app.clock, ctx.workspace.id, ctx.user.id, title, body, visibility)
    if tag_list:
        tags.set_tags(app.conn, app.cache, ctx.workspace.id, document.id, tag_list)
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.create", "document", document.id, {"title": title},
        workspace_id=ctx.workspace.id,
    )
    return common.created(serializers.document_full(document, tag_list, OWNER))


def get_document(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, READ)
    level = access.effective_level(app.conn, app.cache, ctx.user.id, document)
    return common.ok(serializers.document_full(document, tags.get_tags(app.conn, document.id), level))


def get_document_by_slug(app, request, workspace, slug):
    ctx = common.require_member(app, request, workspace)
    document = documents.find_by_slug(app.conn, ctx.workspace.id, slug)
    level = access.require(app.conn, app.cache, ctx.user.id, document, READ)
    return common.ok(serializers.document_full(document, tags.get_tags(app.conn, document.id), level))


def update_document(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    data = common.body(request)
    document = common.load_document(app, ctx, document_id, WRITE)
    expected = validation.require_int(data.get("version"), "version", minimum=1)
    changes = {}
    if "title" in data:
        changes["title"] = validation.clean_title(data["title"])
    if "body" in data:
        changes["body"] = validation.clean_body(data["body"])
    if "visibility" in data:
        if access.effective_level(app.conn, app.cache, ctx.user.id, document) < OWNER:
            raise BadRequest("only the owner can change visibility", field="visibility")
        changes["visibility"] = validation.clean_visibility(data["visibility"])
    if not changes:
        raise BadRequest("nothing to change")
    updated = documents.update_document(
        app.conn, app.clock, ctx.workspace.id, document.id, ctx.user.id, expected_version=expected, **changes
    )
    if "visibility" in changes:
        access.invalidate_document(app.cache, document.id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.update", "document", document.id, {"fields": sorted(changes)},
        workspace_id=ctx.workspace.id,
    )
    level = access.effective_level(app.conn, app.cache, ctx.user.id, updated)
    return common.ok(serializers.document_full(updated, tags.get_tags(app.conn, updated.id), level))


def delete_document(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, OWNER)
    documents.delete_document(app.conn, app.clock, ctx.workspace.id, document.id)
    access.invalidate_document(app.cache, document.id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.delete", "document", document.id,
        workspace_id=ctx.workspace.id,
    )
    return common.no_content()


def restore_document(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, OWNER, include_deleted=True)
    restored = documents.restore_document(app.conn, app.clock, ctx.workspace.id, document.id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.restore", "document", document.id,
        workspace_id=ctx.workspace.id,
    )
    return common.ok(serializers.document_summary(restored))


def list_revisions(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, READ)
    revs = versions.list_revisions(app.conn, document.id)
    return common.ok({"items": [serializers.revision(r) for r in revs]})


def get_revision(app, request, workspace, document_id, version):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, READ)
    rev = versions.get_revision(app.conn, document.id, version)
    data = serializers.revision(rev, with_body=True)
    if version < document.version:
        data["diff_to_current"] = versions.diff_stats(rev.body, document.body)
    return common.ok(data)


def set_tags(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, WRITE)
    tag_list = validation.clean_tags(common.body(request).get("tags"))
    stored = tags.set_tags(app.conn, app.cache, ctx.workspace.id, document.id, tag_list)
    audit.record(
        app.conn, app.clock, ctx.user.id, "document.tags", "document", document.id, {"tags": stored},
        workspace_id=ctx.workspace.id,
    )
    return common.ok({"tags": stored})


def popular_tags(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    limit = common.query_int(request, "limit", 20, minimum=1, maximum=100)
    return common.ok({"items": tags.popular_tags(app.conn, app.cache, ctx.workspace.id, limit)})


def list_grants(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, OWNER)
    items = permissions.list_grants(app.conn, ctx.workspace.id, document.id)
    return common.ok({"items": [serializers.grant(g) for g in items]})


def grant(app, request, workspace, document_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, OWNER)
    data = common.body(request)
    target_id = validation.require_int(data.get("user_id"), "user_id", minimum=1)
    level = permissions.LEVELS[validation.clean_level(data.get("level"))]
    if target_id == document.owner_id:
        raise BadRequest("the owner already has full access", field="user_id")
    if memberships.get_membership(app.conn, ctx.workspace.id, target_id) is None:
        raise BadRequest(f"user {target_id} is not a member of this workspace", field="user_id")
    item = permissions.grant(app.conn, app.clock, ctx.workspace.id, document.id, target_id, level, ctx.user.id)
    access.invalidate_document(app.cache, document.id)
    audit.record(
        app.conn, app.clock, ctx.user.id, "grant.set", "document", document.id,
        {"user_id": target_id, "level": permissions.level_name(level)},
        workspace_id=ctx.workspace.id,
    )
    return common.created(serializers.grant(item))


def revoke(app, request, workspace, document_id, user_id):
    ctx = common.require_member(app, request, workspace)
    document = common.load_document(app, ctx, document_id, OWNER)
    if not permissions.revoke(app.conn, ctx.workspace.id, document.id, user_id):
        raise NotFound(f"user {user_id} has no grant on document {document.id}")
    access.invalidate_document(app.cache, document.id)
    audit.record(app.conn, app.clock, ctx.user.id, "grant.revoke", "document", document.id, {"user_id": user_id})
    return common.no_content()
