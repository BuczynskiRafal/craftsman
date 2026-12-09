"""Importers: create a project in a workspace from an artifact.

Conventions (docs/ARCHITECTURE.md, "Artifacts"):

1. Check the manifest with ``manifest.validate_manifest`` before anything else.
2. Treat every path in the artifact as hostile: write files only through
   ``paths.confine(<project root>, rel)``, and only below ``notes/``/``assets/``.
3. Verify each file's size and sha256 against the manifest.
4. Build the project in ``Workspace.begin_staging()`` and ``commit_staged`` it
   at the end; on any error ``abort_staging`` so nothing half-imported remains.
5. Settings arrive redacted; drop the placeholders with ``redact.strip_redacted``.
6. The imported project gets a fresh id in the target workspace.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from . import paths
from .atomic import atomic_write
from .errors import ManifestError
from .exporters import decode_content
from .jsonio import load_path
from .manifest import validate_manifest
from .project import CONTENT_DIRS, Project
from .redact import strip_redacted
from .workspace import Workspace


def check_blob(entry: dict, data: bytes) -> None:
    if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ManifestError(f"content of {entry['path']} does not match the manifest")


def write_project_file(root: Path, rel: str, data: bytes) -> None:
    if rel.split("/", 1)[0] not in CONTENT_DIRS:
        raise ManifestError(f"not a project file path: {rel!r}")
    atomic_write(paths.confine(root, rel), data)


def import_json(workspace: Workspace, source: Path | str) -> Project:
    """Import a ``json-export`` file; returns the new project."""
    doc = load_path(source, what="JSON export")
    if not isinstance(doc, dict):
        raise ManifestError("JSON export must be an object")
    manifest = validate_manifest(doc.get("manifest"), kind="json-export")
    contents = doc.get("contents")
    if not isinstance(contents, dict):
        raise ManifestError("JSON export lacks contents")
    listed = {entry["path"] for entry in manifest["files"]}
    if set(contents) != listed:
        raise ManifestError("contents do not match the manifest file list")

    staging = workspace.begin_staging()
    try:
        project_id = workspace.new_project_id()
        Project.initialize(
            staging,
            project_id=project_id,
            name=manifest["project"]["name"],
            clock=workspace.clock,
            settings=strip_redacted(manifest["settings"]),
        )
        for entry in manifest["files"]:
            data = decode_content(contents[entry["path"]])
            check_blob(entry, data)
            write_project_file(staging, entry["path"], data)
        project = workspace.commit_staged(staging, project_id)
    except BaseException:
        workspace.abort_staging(staging)
        raise
    workspace.audit.record(
        "project.import", project_id=project.id, source="json-export", files=len(manifest["files"])
    )
    return project
