"""Route table: (method, path pattern) -> handler.

Patterns use ``{name}`` for a path segment and ``{name:int}`` for a positive integer segment; the
captured values are passed to the handler as keyword arguments.
"""

from __future__ import annotations

import re
from typing import Callable, NamedTuple

from .errors import MethodNotAllowed, NotFound
from .handlers import attachments as attachment_handlers
from .handlers import audit as audit_handlers
from .handlers import docs as doc_handlers
from .handlers import search as search_handlers
from .handlers import users as user_handlers
from .handlers import workspaces as workspace_handlers

_PARAM = re.compile(r"\{(\w+)(?::(int))?\}")


class Route(NamedTuple):
    method: str
    pattern: str
    regex: re.Pattern
    converters: dict
    handler: Callable


def compile_route(method: str, pattern: str, handler: Callable) -> Route:
    converters: dict = {}
    regex = "^"
    last = 0
    for match in _PARAM.finditer(pattern):
        regex += re.escape(pattern[last : match.start()])
        name, kind = match.group(1), match.group(2)
        if kind == "int":
            regex += rf"(?P<{name}>[1-9][0-9]*)"
            converters[name] = int
        else:
            regex += rf"(?P<{name}>[^/]+)"
        last = match.end()
    regex += re.escape(pattern[last:]) + "$"
    return Route(method, pattern, re.compile(regex), converters, handler)


ROUTES = [
    compile_route(method, pattern, handler)
    for method, pattern, handler in [
        ("POST", "/login", user_handlers.login),
        ("POST", "/logout", user_handlers.logout),
        ("GET", "/me", user_handlers.me),
        ("GET", "/users", user_handlers.list_users),
        ("POST", "/users", user_handlers.create_user),
        ("GET", "/audit", audit_handlers.list_entries),
        ("GET", "/workspaces", workspace_handlers.list_my_workspaces),
        ("POST", "/workspaces", workspace_handlers.create_workspace),
        ("GET", "/w/{workspace}", workspace_handlers.get_workspace),
        ("PATCH", "/w/{workspace}", workspace_handlers.rename_workspace),
        ("GET", "/w/{workspace}/settings", workspace_handlers.get_settings),
        ("PATCH", "/w/{workspace}/settings", workspace_handlers.update_settings),
        ("GET", "/w/{workspace}/members", workspace_handlers.list_members),
        ("POST", "/w/{workspace}/members", workspace_handlers.add_member),
        ("PATCH", "/w/{workspace}/members/{user_id:int}", workspace_handlers.change_role),
        ("DELETE", "/w/{workspace}/members/{user_id:int}", workspace_handlers.remove_member),
        ("GET", "/w/{workspace}/audit", audit_handlers.list_workspace_entries),
        ("POST", "/w/{workspace}/export", attachment_handlers.export_workspace),
        ("GET", "/w/{workspace}/docs", doc_handlers.list_documents),
        ("POST", "/w/{workspace}/docs", doc_handlers.create_document),
        ("GET", "/w/{workspace}/docs/by-slug/{slug}", doc_handlers.get_document_by_slug),
        ("GET", "/w/{workspace}/docs/{document_id:int}", doc_handlers.get_document),
        ("PATCH", "/w/{workspace}/docs/{document_id:int}", doc_handlers.update_document),
        ("DELETE", "/w/{workspace}/docs/{document_id:int}", doc_handlers.delete_document),
        ("POST", "/w/{workspace}/docs/{document_id:int}/restore", doc_handlers.restore_document),
        ("GET", "/w/{workspace}/docs/{document_id:int}/revisions", doc_handlers.list_revisions),
        ("GET", "/w/{workspace}/docs/{document_id:int}/revisions/{version:int}", doc_handlers.get_revision),
        ("PUT", "/w/{workspace}/docs/{document_id:int}/tags", doc_handlers.set_tags),
        ("GET", "/w/{workspace}/docs/{document_id:int}/grants", doc_handlers.list_grants),
        ("POST", "/w/{workspace}/docs/{document_id:int}/grants", doc_handlers.grant),
        ("DELETE", "/w/{workspace}/docs/{document_id:int}/grants/{user_id:int}", doc_handlers.revoke),
        ("GET", "/w/{workspace}/tags/popular", doc_handlers.popular_tags),
        ("GET", "/w/{workspace}/search", search_handlers.search),
        ("GET", "/w/{workspace}/docs/{document_id:int}/attachments", attachment_handlers.list_attachments),
        ("POST", "/w/{workspace}/docs/{document_id:int}/attachments", attachment_handlers.upload),
        ("POST", "/w/{workspace}/docs/{document_id:int}/export", attachment_handlers.export_document),
        ("GET", "/w/{workspace}/attachments/{attachment_id:int}", attachment_handlers.download),
        ("DELETE", "/w/{workspace}/attachments/{attachment_id:int}", attachment_handlers.delete),
    ]
]


def match(method: str, path: str, routes=ROUTES) -> tuple[Callable, dict]:
    """The handler and its keyword arguments for a request; NotFound or MethodNotAllowed."""
    allowed = []
    for route in routes:
        found = route.regex.match(path)
        if not found:
            continue
        if route.method != method:
            allowed.append(route.method)
            continue
        params = {name: route.converters.get(name, str)(value) for name, value in found.groupdict().items()}
        return route.handler, params
    if allowed:
        raise MethodNotAllowed(f"{method} not allowed on {path}", allowed=sorted(allowed))
    raise NotFound(f"no route for {path}")
