"""Document handlers: CRUD, revisions, tags and grants."""

from __future__ import annotations

from .. import access, audit, documents, permissions, serializers, tags, users, validation, versions
from ..errors import BadRequest, NotFound
from ..permissions import OWNER, READ, WRITE
from . import common


def list_documents(app, request):
    user = common.require_user(app, request)
    limit, offset = common.page(request)
    mine = common.query(request, "mine") == "1"
    candidates = documents.list_documents(
        app.conn, owner_id=user.id if mine else None, limit=limit + offset + 200, offset=0
    )
    readable = access.filter_readable(app.conn, app.cache, user.id, candidates)[offset : offset + limit]
    tag_map = tags.tags_for_documents(app.conn, [d.id for d in readable])
    return common.ok({"items": [serializers.document_summary(d, tag_map[d.id]) for d in readable]})


def create_document(app, request):
    user = common.require_user(app, request)
    data = common.body(request)
    title = validation.clean_title(data.get("title"))
    body = validation.clean_body(data.get("body"))
    visibility = validation.clean_visibility(data.get("visibility", "private"))
    tag_list = validation.clean_tags(data.get("tags", []))
    document = documents.create_document(app.conn, app.clock, user.id, title, body, visibility)
    if tag_list:
        tags.set_tags(app.conn, app.cache, document.id, tag_list)
    audit.record(app.conn, app.clock, user.id, "document.create", "document", document.id, {"title": title})
    return common.created(serializers.document_full(document, tag_list, OWNER))


def get_document(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, READ)
    level = access.effective_level(app.conn, app.cache, user.id, document)
    return common.ok(serializers.document_full(document, tags.get_tags(app.conn, document.id), level))


def get_document_by_slug(app, request, slug):
    user = common.require_user(app, request)
    document = documents.find_by_slug(app.conn, slug)
    level = access.require(app.conn, app.cache, user.id, document, READ)
    return common.ok(serializers.document_full(document, tags.get_tags(app.conn, document.id), level))


def update_document(app, request, document_id):
    user = common.require_user(app, request)
    data = common.body(request)
    document = common.load_document(app, user, document_id, WRITE)
    expected = validation.require_int(data.get("version"), "version", minimum=1)
    changes = {}
    if "title" in data:
        changes["title"] = validation.clean_title(data["title"])
    if "body" in data:
        changes["body"] = validation.clean_body(data["body"])
    if "visibility" in data:
        if document.owner_id != user.id:
            raise BadRequest("only the owner can change visibility", field="visibility")
        changes["visibility"] = validation.clean_visibility(data["visibility"])
    if not changes:
        raise BadRequest("nothing to change")
    updated = documents.update_document(app.conn, app.clock, document.id, user.id, expected_version=expected, **changes)
    if "visibility" in changes:
        access.invalidate_document(app.cache, document.id)
    audit.record(app.conn, app.clock, user.id, "document.update", "document", document.id, {"fields": sorted(changes)})
    level = access.effective_level(app.conn, app.cache, user.id, updated)
    return common.ok(serializers.document_full(updated, tags.get_tags(app.conn, updated.id), level))


def delete_document(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, OWNER)
    documents.delete_document(app.conn, app.clock, document.id)
    access.invalidate_document(app.cache, document.id)
    audit.record(app.conn, app.clock, user.id, "document.delete", "document", document.id)
    return common.no_content()


def restore_document(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, OWNER, include_deleted=True)
    restored = documents.restore_document(app.conn, app.clock, document.id)
    audit.record(app.conn, app.clock, user.id, "document.restore", "document", document.id)
    return common.ok(serializers.document_summary(restored))


def list_revisions(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, READ)
    revs = versions.list_revisions(app.conn, document.id)
    return common.ok({"items": [serializers.revision(r) for r in revs]})


def get_revision(app, request, document_id, version):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, READ)
    rev = versions.get_revision(app.conn, document.id, version)
    data = serializers.revision(rev, with_body=True)
    if version < document.version:
        data["diff_to_current"] = versions.diff_stats(rev.body, document.body)
    return common.ok(data)


def set_tags(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, WRITE)
    tag_list = validation.clean_tags(common.body(request).get("tags"))
    stored = tags.set_tags(app.conn, app.cache, document.id, tag_list)
    audit.record(app.conn, app.clock, user.id, "document.tags", "document", document.id, {"tags": stored})
    return common.ok({"tags": stored})


def popular_tags(app, request):
    common.require_user(app, request)
    limit = common.query_int(request, "limit", 20, minimum=1, maximum=100)
    return common.ok({"items": tags.popular_tags(app.conn, app.cache, limit)})


def list_grants(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, OWNER)
    return common.ok({"items": [serializers.grant(g) for g in permissions.list_grants(app.conn, document.id)]})


def grant(app, request, document_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, OWNER)
    data = common.body(request)
    target_id = validation.require_int(data.get("user_id"), "user_id", minimum=1)
    level = permissions.LEVELS[validation.clean_level(data.get("level"))]
    if target_id == document.owner_id:
        raise BadRequest("the owner already has full access", field="user_id")
    try:
        users.get_user(app.conn, target_id)
    except NotFound:
        raise BadRequest(f"no user {target_id}", field="user_id") from None
    item = permissions.grant(app.conn, app.clock, document.id, target_id, level, user.id)
    access.invalidate_document(app.cache, document.id)
    audit.record(
        app.conn, app.clock, user.id, "grant.set", "document", document.id,
        {"user_id": target_id, "level": permissions.level_name(level)},
    )
    return common.created(serializers.grant(item))


def revoke(app, request, document_id, user_id):
    user = common.require_user(app, request)
    document = common.load_document(app, user, document_id, OWNER)
    if not permissions.revoke(app.conn, document.id, user_id):
        raise NotFound(f"user {user_id} has no grant on document {document.id}")
    access.invalidate_document(app.cache, document.id)
    audit.record(app.conn, app.clock, user.id, "grant.revoke", "document", document.id, {"user_id": user_id})
    return common.no_content()
