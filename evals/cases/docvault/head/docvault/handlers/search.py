"""Search handler."""

from __future__ import annotations

from .. import search as search_module
from .. import serializers, validation
from . import common


def search(app, request, workspace):
    ctx = common.require_member(app, request, workspace)
    defaults = common.settings(app, ctx)
    text = common.query(request, "q", "")
    sort = common.query(request, "sort", defaults["search_sort"])
    order = validation.clean_order(common.query(request, "order", defaults["search_order"]))
    limit, offset = common.page(request)
    result = search_module.search(
        app.conn, app.cache, ctx.workspace.id, ctx.user.id, text, sort=sort, order=order, limit=limit, offset=offset
    )
    terms = search_module.parse_query(text).terms
    return common.ok(
        {
            "items": [serializers.search_hit(d, terms) for d in result.items],
            "total": result.total,
            "limit": limit,
            "offset": offset,
        }
    )
