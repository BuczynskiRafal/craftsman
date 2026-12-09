"""Project documents and artifact manifests.

Two kinds of documents live here.

``project.json`` (the *project document*) sits in every project directory::

    {"schema_version": 3, "id": "p-...", "name": "...", "created_at": "...",
     "updated_at": "...", "settings": {...}}

Older documents (schema 1 used ``title``; schema 2 used ``config``) are upgraded
on load by :func:`upgrade_project_doc`.

An *artifact manifest* describes a project inside something we hand to another
machine (a JSON export, a bundle)::

    {"schema_version": 3, "kind": "json-export" | "bundle",
     "generator": "projkit 2.4.0",
     "project": {"id", "name", "created_at", "updated_at"},
     "settings": {... shareable settings, see redact.py ...},
     "files": [{"path": "notes/a.md", "size": 12, "sha256": "..."}, ...]}

Writers build manifests with :func:`build_manifest` and readers check them with
:func:`validate_manifest` before touching anything else in the artifact. The
schema version is the compatibility contract between projkit installations:
readers refuse manifests from a newer schema (we never guess at a format we do
not know) and from schemas older than :data:`MIN_ARTIFACT_SCHEMA`.
"""

from __future__ import annotations

import hashlib
import re
from typing import TYPE_CHECKING, Any, Iterable

from . import __version__
from .errors import ManifestError, UnsafePath
from .paths import normalize_rel

if TYPE_CHECKING:  # pragma: no cover
    from .project import Project

SCHEMA_VERSION = 3
MIN_ARTIFACT_SCHEMA = 3
ARTIFACT_KINDS = ("json-export", "bundle")
GENERATOR = f"projkit {__version__}"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
PROJECT_KEYS = ("id", "name", "created_at", "updated_at")


def upgrade_project_doc(doc: Any) -> dict[str, Any]:
    """Return ``doc`` upgraded to :data:`SCHEMA_VERSION` (a new dict)."""
    if not isinstance(doc, dict):
        raise ManifestError("project document must be a JSON object")
    version = doc.get("schema_version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        raise ManifestError(f"bad schema_version: {version!r}")
    if version > SCHEMA_VERSION:
        raise ManifestError(f"project was written by a newer projkit (schema {version} > {SCHEMA_VERSION})")
    out = dict(doc)
    if version < 2:
        out["name"] = out.pop("title", out.get("name"))
        version = 2
    if version < 3:
        out["settings"] = out.pop("config", out.get("settings") or {})
        version = 3
    out["schema_version"] = version
    out.setdefault("settings", {})
    for key in PROJECT_KEYS:
        if not isinstance(out.get(key), str):
            raise ManifestError(f"project document lacks {key!r}")
    if not isinstance(out["settings"], dict):
        raise ManifestError("settings must be an object")
    return out


def file_entry(path: str, data: bytes) -> dict[str, Any]:
    return {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def build_manifest(
    kind: str, project: "Project", entries: Iterable[dict[str, Any]], *, settings: dict[str, Any]
) -> dict[str, Any]:
    """Artifact manifest for ``project``.

    ``entries`` are :func:`file_entry` dicts; they are sorted by path here.
    ``settings`` must already be fit to leave the machine (see ``redact.py``):
    this function stores what it is given.
    """
    if kind not in ARTIFACT_KINDS:
        raise ManifestError(f"unknown artifact kind: {kind!r}")
    files = sorted((dict(e) for e in entries), key=lambda e: e["path"])
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "generator": GENERATOR,
        "project": {
            "id": project.id,
            "name": project.name,
            "created_at": project.created_at,
            "updated_at": project.updated_at,
        },
        "settings": settings,
        "files": files,
    }


def validate_manifest(data: Any, *, kind: str | None = None) -> dict[str, Any]:
    """Check an artifact manifest; return it unchanged or raise ``ManifestError``.

    File paths are checked with :func:`paths.normalize_rel`; a manifest naming an
    unsafe path is rejected as a whole.
    """
    if not isinstance(data, dict):
        raise ManifestError("manifest must be a JSON object")
    version = data.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise ManifestError("manifest lacks an integer schema_version")
    if version > SCHEMA_VERSION:
        raise ManifestError(f"artifact was written by a newer projkit (schema {version} > {SCHEMA_VERSION})")
    if version < MIN_ARTIFACT_SCHEMA:
        raise ManifestError(f"artifact schema {version} is too old; re-export it with a current projkit")
    if data.get("kind") not in ARTIFACT_KINDS:
        raise ManifestError(f"unknown artifact kind: {data.get('kind')!r}")
    if kind is not None and data["kind"] != kind:
        raise ManifestError(f"expected a {kind} manifest, got {data['kind']}")
    project = data.get("project")
    if not isinstance(project, dict) or any(not isinstance(project.get(k), str) for k in PROJECT_KEYS):
        raise ManifestError("manifest project block is incomplete")
    if not isinstance(data.get("settings"), dict):
        raise ManifestError("manifest settings must be an object")
    files = data.get("files")
    if not isinstance(files, list):
        raise ManifestError("manifest files must be a list")
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise ManifestError("manifest file entry must be an object")
        path = entry.get("path")
        try:
            clean = normalize_rel(path)
        except UnsafePath as exc:
            raise ManifestError(f"unsafe path in manifest: {path!r}") from exc
        if clean != path:
            raise ManifestError(f"path is not normalized: {path!r}")
        if path in seen:
            raise ManifestError(f"duplicate path in manifest: {path!r}")
        seen.add(path)
        size = entry.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise ManifestError(f"bad size for {path!r}")
        if not isinstance(entry.get("sha256"), str) or not _SHA256.match(entry["sha256"]):
            raise ManifestError(f"bad sha256 for {path!r}")
    return data
