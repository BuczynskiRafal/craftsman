"""Exporters: turn a project into a single file another machine can read.

Conventions every exporter follows (docs/ARCHITECTURE.md, "Artifacts"):

1. File content comes from ``Project.read_bytes`` (exact bytes), never from the
   editor view. A project file that cannot be read safely (for example a symlink
   pointing outside the project, which ``paths.confine`` rejects) aborts the
   export with ``UnsafePath``.
2. Settings are written as ``redact.redact_settings(project.settings)``.
3. Metadata goes into an artifact manifest built with ``manifest.build_manifest``.
4. Output is reproducible: ``jsonio`` for JSON, no current time anywhere.
5. The destination is written with ``atomic.atomic_write`` / ``atomic_writer``;
   a failed export leaves no partial file and keeps a previous file intact.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from .atomic import atomic_write
from .jsonio import dump_bytes
from .manifest import build_manifest, file_entry
from .project import Project
from .redact import redact_settings


def encode_content(data: bytes) -> dict[str, str]:
    try:
        return {"encoding": "utf-8", "data": data.decode("utf-8")}
    except UnicodeDecodeError:
        return {"encoding": "base64", "data": base64.b64encode(data).decode("ascii")}


def decode_content(blob: Any) -> bytes:
    from .errors import ManifestError

    if not isinstance(blob, dict) or not isinstance(blob.get("data"), str):
        raise ManifestError("bad content entry")
    if blob.get("encoding") == "utf-8":
        return blob["data"].encode("utf-8")
    if blob.get("encoding") == "base64":
        try:
            return base64.b64decode(blob["data"].encode("ascii"), validate=True)
        except ValueError as exc:
            raise ManifestError("bad base64 content") from exc
    raise ManifestError(f"unknown content encoding: {blob.get('encoding')!r}")


def export_json(project: Project, dest: Path | str) -> Path:
    """Write the whole project as one JSON document (kind ``json-export``)."""
    entries = []
    contents: dict[str, dict[str, str]] = {}
    for rel in project.iter_files():
        data = project.read_bytes(rel)
        entries.append(file_entry(rel, data))
        contents[rel] = encode_content(data)
    manifest = build_manifest("json-export", project, entries, settings=redact_settings(project.settings))
    dest = Path(dest)
    atomic_write(dest, dump_bytes({"manifest": manifest, "contents": contents}))
    return dest


def render_markdown(project: Project) -> str:
    """Human-readable single document: front matter, then every note, then an asset list."""
    lines = ["---", f"project: {project.name}", f"updated: {project.updated_at}"]
    settings = redact_settings(project.settings)
    for key in sorted(settings):
        lines.append(f"setting.{key}: {settings[key]!r}")
    lines += ["---", ""]
    for note in project.notes():
        lines += [f"## {note.title}", f"<!-- {note.path} -->", "", note.text.rstrip("\n"), ""]
    assets = project.assets()
    if assets:
        lines += ["## Assets", ""]
        lines += [f"- {asset.path} ({asset.size} bytes)" for asset in assets]
        lines.append("")
    return "\n".join(lines)


def export_markdown(project: Project, dest: Path | str) -> Path:
    """Write :func:`render_markdown` output (for reading, not for re-import)."""
    dest = Path(dest)
    atomic_write(dest, render_markdown(project).encode("utf-8"))
    return dest
