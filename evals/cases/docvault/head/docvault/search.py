"""Full-text-ish search over titles and bodies.

The query language is a list of words; every word must occur in the title or the body (case
insensitive, substring match). ``tag:NAME`` restricts to documents with that tag and
``"quoted phrases"`` are matched as a whole. A search covers one workspace, and results are limited
to documents the user can read.
"""

from __future__ import annotations

import shlex
import sqlite3
from dataclasses import dataclass, field

from . import access, documents, textutil
from .errors import BadRequest
from .models import Document

SORT_COLUMNS = {
    "updated": "d.updated_at",
    "created": "d.created_at",
    "title": "d.title COLLATE NOCASE",
}
MAX_TERMS = 10


@dataclass
class Query:
    terms: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.terms and not self.tags


@dataclass
class SearchResult:
    items: list[Document]
    total: int


def parse_query(text: str) -> Query:
    try:
        parts = shlex.split(text or "")
    except ValueError:
        raise BadRequest("unbalanced quotes in query", field="q") from None
    query = Query()
    for part in parts:
        if part.lower().startswith("tag:"):
            tag = part[4:].strip().lower()
            if tag:
                query.tags.append(tag)
        elif part.strip():
            query.terms.append(textutil.normalize(part))
    if len(query.terms) + len(query.tags) > MAX_TERMS:
        raise BadRequest(f"at most {MAX_TERMS} terms", field="q")
    return query


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def sort_column(sort: str) -> str:
    try:
        return SORT_COLUMNS[sort]
    except KeyError:
        raise BadRequest(f"sort must be one of {', '.join(SORT_COLUMNS)}", field="sort") from None


def search(
    conn: sqlite3.Connection,
    cache,
    workspace_id: int,
    user_id: int,
    text: str,
    *,
    sort: str = "updated",
    order: str = "desc",
    limit: int = 20,
    offset: int = 0,
) -> SearchResult:
    """Documents of one workspace that match ``text`` and that the user can read.

    ``sort`` is a key of :data:`SORT_COLUMNS`; ``order`` is ``asc`` or ``desc`` (see
    :func:`docvault.validation.clean_order`). Documents with the same sort value come in id order,
    in the same direction.
    """
    query = parse_query(text)
    column = sort_column(sort)
    direction = order.upper()
    where = ["d.workspace_id = ?", "d.deleted_at IS NULL"]
    params: list = [workspace_id]
    for term in query.terms:
        where.append("(d.title LIKE ? ESCAPE '\\' OR d.body LIKE ? ESCAPE '\\')")
        params.extend([_like(term), _like(term)])
    for tag in query.tags:
        where.append("d.id IN (SELECT document_id FROM tags WHERE workspace_id = ? AND tag = ?)")
        params.extend([workspace_id, tag])
    sql = (
        f"SELECT {documents.D_COLUMNS} FROM documents d WHERE {' AND '.join(where)}"
        f" ORDER BY {column} {direction}, d.id {direction}"
    )
    candidates = [Document.from_row(r) for r in conn.execute(sql, params)]
    readable = access.filter_readable(conn, cache, user_id, candidates)
    return SearchResult(readable[offset : offset + limit], len(readable))
