"""Release directories.

A release is a directory releases/<id> whose id is the UTC start time of its deploy
(see clock.release_id), so sorting ids sorts releases by age. A release is complete once its
INFO_FILE exists: create_release() writes it as the very last step. cleanup.remove_incomplete()
relies on that to find leftovers of interrupted deploys.

list_releases() is memoized per target root because status, rollback, prune and the plugins
all ask for it, several times per command. Code that creates or removes a release directory
must go through create_release()/remove_release() or call invalidate() itself.
"""

import os

from . import fsutil
from .errors import ReleaseError
from .paths import is_release_id

INFO_FILE = "RELEASE"


class _ReleaseIndex:
    def __init__(self):
        self._ids = {}

    def get(self, root):
        return self._ids.get(root)

    def put(self, root, ids):
        self._ids[root] = tuple(ids)

    def invalidate(self, root=None):
        if root is None:
            self._ids.clear()
        else:
            self._ids.pop(root, None)


_INDEX = _ReleaseIndex()


def invalidate(layout=None):
    """Forget the memoized release list of ``layout`` (of every target when None)."""
    _INDEX.invalidate(None if layout is None else layout.root)


def _scan(layout):
    try:
        names = os.listdir(layout.releases_dir)
    except FileNotFoundError:
        return []
    return sorted(
        n for n in names if is_release_id(n) and os.path.isdir(os.path.join(layout.releases_dir, n))
    )


def list_releases(layout):
    """Release ids of the target, oldest first."""
    ids = _INDEX.get(layout.root)
    if ids is None:
        ids = _scan(layout)
        _INDEX.put(layout.root, ids)
    return list(ids)


def current_release(layout):
    """The id of the live release, or None when nothing is deployed yet."""
    try:
        target = os.readlink(layout.current_link)
    except (FileNotFoundError, OSError):
        return None
    name = os.path.basename(os.path.normpath(target))
    return name if is_release_id(name) else None


def release_exists(layout, release_id):
    return os.path.isdir(layout.release_path(release_id))


def create_release(layout, release_id, staged_dir, info):
    """Move a complete staging directory into releases/ and mark it complete.

    ``info`` is a JSON-serializable dict stored as the release's INFO_FILE. Returns the path
    of the new release.
    """
    path = layout.release_path(release_id)
    if os.path.lexists(path):
        raise ReleaseError(f"release {release_id} already exists")
    fsutil.ensure_dir(layout.releases_dir)
    os.replace(staged_dir, path)
    invalidate(layout)
    record = dict(info)
    record["id"] = release_id
    fsutil.atomic_write_json(os.path.join(path, INFO_FILE), record)
    return path


def remove_release(layout, release_id):
    """Delete a release directory. The live release cannot be removed."""
    if release_id == current_release(layout):
        raise ReleaseError(f"release {release_id} is live and cannot be removed")
    fsutil.remove_tree(layout.release_path(release_id))
    invalidate(layout)


def release_info(layout, release_id):
    """The stored info of a release, or None when it has none (incomplete release)."""
    path = os.path.join(layout.release_path(release_id), INFO_FILE)
    try:
        return fsutil.read_json(path)
    except FileNotFoundError:
        return None


def describe(layout):
    """Rows (id, is_current, info) for every release, oldest first."""
    current = current_release(layout)
    return [(rid, rid == current, release_info(layout, rid)) for rid in list_releases(layout)]
