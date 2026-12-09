"""The release manifest: <release>/manifest.json.

Every release deployed by this version has a manifest describing where it came from::

    {
      "id": "20261203141512",
      "target": "web",
      "created_at": "2026-12-03T14:15:12Z",
      "activated_at": "2026-12-03T14:15:20Z",
      "user": "ci",
      "ref": "main",
      "message": "Fix checkout totals",
      "source": "source" | "archive:app-1.4.2.tar.gz",
      "digest": "<sha256 of the release tree or of the archive>",
      "files": 812,
      "size": 10485760,
      "timings_ms": {"build": 5321.4, "install": 210.0}
    }

``activated_at`` is when the deploy that created the release switched to it; a rollback to the
release later does not change it. The manifest supersedes the RELEASE info file; releases
created before it only have RELEASE (see releases.release_info()).
"""

import json
import os
from pathlib import Path

from . import fsutil
from .clock import iso

MANIFEST_FILE = "manifest.json"
FORMAT_VERSION = 1


def manifest_path(release_path):
    return os.path.join(release_path, MANIFEST_FILE)


def build(plan, ctx, watch):
    """The manifest dict of a planned release, before activation."""
    return {
        "format": FORMAT_VERSION,
        "id": plan.release,
        "target": ctx.name,
        "created_at": iso(ctx.clock.now()),
        "activated_at": None,
        "user": ctx.user,
        "ref": ctx.options.ref,
        "message": ctx.options.message,
        "source": plan.source,
        "digest": plan.digest,
        "files": plan.files,
        "size": plan.size,
        "timings_ms": watch.laps(),
    }


def write(release_path, manifest):
    fsutil.atomic_write_json(manifest_path(release_path), manifest)


def read(release_path):
    """The manifest of a release; FileNotFoundError when it has none."""
    return fsutil.read_json(manifest_path(release_path))


def mark_activated(release_path, at):
    """Record when the release went live by its own deploy (a later rollback to it does not)."""
    data = read(release_path)
    data["activated_at"] = iso(at)
    Path(manifest_path(release_path)).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return data


def summary(manifest):
    """One line for 'deploykit releases' and 'status'."""
    parts = []
    if manifest.get("ref"):
        parts.append(manifest["ref"])
    source = manifest.get("source", "")
    if source.startswith("archive:"):
        parts.append(source[len("archive:"):])
    if manifest.get("message"):
        parts.append(repr(manifest["message"][:50]))
    return " ".join(parts)
