"""Search handler."""

from __future__ import annotations

from .. import search as search_module
from .. import serializers
from . import common


def search(app, request):
    user = common.require_user(app, request)
    text = common.query(request, "q", "")
    sort = common.query(request, "sort", "updated")
    limit, offset = common.page(request)
    result = search_module.search(app.conn, app.cache, user.id, text, sort=sort, limit=limit, offset=offset)
    terms = search_module.parse_query(text).terms
    return common.ok(
        {
            "items": [serializers.search_hit(d, terms) for d in result.items],
            "total": result.total,
            "limit": limit,
            "offset": offset,
        }
    )
