"""Write a REVISION file with the release id and artifact digest into every release.

Applications read it to report which release they run.
"""

import os

from ..fsutil import atomic_write_text

REVISION_FILE = "REVISION"


def write_revision(layout, release, artifact=None, **_payload):
    if artifact is None:
        return
    text = f"{release} {artifact.digest}\n"
    atomic_write_text(os.path.join(artifact.path, REVISION_FILE), text)


def register(registry):
    registry.register("after_build", write_revision, name="revision")
