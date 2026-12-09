"""Switching the live release.

The current symlink is relative (current -> releases/<id>) so a target root can be moved or
mounted elsewhere. It is always replaced with fsutil.atomic_symlink(): there is no moment in
which 'current' is missing or points at a half-written release.
"""

import os

from .errors import ReleaseError
from .fsutil import atomic_symlink
from .paths import RELEASES


def activate(layout, release_id):
    """Point current at ``release_id``. Returns the id that was live before (or None)."""
    path = layout.release_path(release_id)
    if not os.path.isdir(path):
        raise ReleaseError(f"release {release_id} does not exist")
    previous = None
    try:
        previous = os.path.basename(os.readlink(layout.current_link))
    except (FileNotFoundError, OSError):
        previous = None
    atomic_symlink(os.path.join(RELEASES, release_id), layout.current_link)
    return previous


def deactivate(layout):
    """Remove the current symlink (used by 'deploykit retire')."""
    try:
        os.unlink(layout.current_link)
    except FileNotFoundError:
        return False
    return True
