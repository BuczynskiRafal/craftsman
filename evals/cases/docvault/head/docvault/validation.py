"""Input validation.

Handlers validate everything that comes from a request with these helpers before it reaches a
repository; the helpers raise :class:`~docvault.errors.BadRequest` with the field name.
"""

from __future__ import annotations

import os
import re
import unicodedata

from .errors import BadRequest

MAX_TITLE = 200
MAX_BODY = 200_000
MAX_TAG = 40
MAX_TAGS = 20
MAX_FILENAME = 120
MAX_NAME = 80
MAX_SLUG = 40

VISIBILITIES = ("private", "shared")
LEVEL_NAMES = ("read", "write")

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TAG = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
RESERVED_SLUGS = ("new", "admin", "api", "settings")
_ORDER = re.compile(r"^(asc|desc)", re.IGNORECASE)
_CONTENT_TYPE = re.compile(r"^[a-z0-9.+-]+/[a-z0-9.+-]+$")


def require_str(value, field: str, *, max_len: int, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise BadRequest(f"{field} must be a string", field=field)
    value = value.strip()
    if not value and not allow_empty:
        raise BadRequest(f"{field} must not be empty", field=field)
    if len(value) > max_len:
        raise BadRequest(f"{field} is longer than {max_len} characters", field=field)
    return value


def require_int(value, field: str, *, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool):
        raise BadRequest(f"{field} must be an integer", field=field)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value)
    if not isinstance(value, int):
        raise BadRequest(f"{field} must be an integer", field=field)
    if minimum is not None and value < minimum:
        raise BadRequest(f"{field} must be at least {minimum}", field=field)
    if maximum is not None and value > maximum:
        raise BadRequest(f"{field} must be at most {maximum}", field=field)
    return value


def clean_title(value) -> str:
    return require_str(value, "title", max_len=MAX_TITLE)


def clean_body(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise BadRequest("body must be a string", field="body")
    if len(value) > MAX_BODY:
        raise BadRequest(f"body is longer than {MAX_BODY} characters", field="body")
    return value


def clean_name(value) -> str:
    return require_str(value, "name", max_len=MAX_NAME)


def clean_slug(value) -> str:
    """A workspace slug: 2 to 40 of a-z, 0-9 and inner dashes; used in URLs and export paths."""
    slug = require_str(value, "slug", max_len=MAX_SLUG).lower()
    if not _SLUG.match(slug) or "--" in slug:
        raise BadRequest("slug may only contain a-z, 0-9 and single inner dashes", field="slug")
    if slug in RESERVED_SLUGS:
        raise BadRequest(f"slug {slug!r} is reserved", field="slug")
    return slug


def clean_order(value) -> str:
    """A sort direction, ``asc`` or ``desc`` in any case; returned in lower case."""
    order = require_str(value, "order", max_len=MAX_NAME)
    if not _ORDER.match(order):
        raise BadRequest("order must be asc or desc", field="order")
    return order.lower()


def clean_email(value) -> str:
    email = require_str(value, "email", max_len=254).lower()
    if not _EMAIL.match(email):
        raise BadRequest("email is not a valid address", field="email")
    return email


def clean_tag(value) -> str:
    tag = require_str(value, "tag", max_len=MAX_TAG).lower()
    if not _TAG.match(tag):
        raise BadRequest(f"tag {tag!r} may only contain a-z, 0-9, '-' and '_'", field="tag")
    return tag


def clean_tags(values) -> list[str]:
    if not isinstance(values, list):
        raise BadRequest("tags must be a list", field="tags")
    if len(values) > MAX_TAGS:
        raise BadRequest(f"at most {MAX_TAGS} tags", field="tags")
    seen: list[str] = []
    for value in values:
        tag = clean_tag(value)
        if tag not in seen:
            seen.append(tag)
    return seen


def clean_visibility(value) -> str:
    if value not in VISIBILITIES:
        raise BadRequest(f"visibility must be one of {', '.join(VISIBILITIES)}", field="visibility")
    return value


def clean_level(value) -> str:
    if value not in LEVEL_NAMES:
        raise BadRequest(f"level must be one of {', '.join(LEVEL_NAMES)}", field="level")
    return value


def clean_filename(value) -> str:
    """A safe file name: the last path component, no control characters, not ``.``/``..``.

    Uploads keep their file name in the database and in exports, so this is the only place that
    decides what a stored file name may look like.
    """
    name = require_str(value, "filename", max_len=1000)
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip()
    if name in ("", ".", "..") or name.startswith("."):
        raise BadRequest("filename is not allowed", field="filename")
    stem, ext = os.path.splitext(name)
    if len(name) > MAX_FILENAME:
        name = stem[: MAX_FILENAME - len(ext)] + ext
    return name


def clean_content_type(value) -> str:
    if value is None:
        return "application/octet-stream"
    content_type = require_str(value, "content_type", max_len=100).lower()
    if not _CONTENT_TYPE.match(content_type):
        raise BadRequest("content_type is not a valid media type", field="content_type")
    return content_type
