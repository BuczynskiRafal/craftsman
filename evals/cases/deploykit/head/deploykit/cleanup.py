"""Removing releases that are no longer needed."""

import os

from . import releases


def prune_candidates(layout, keep):
    """Ids that prune() would remove: all but the ``keep`` newest, never the live one."""
    if keep < 1:
        raise ValueError("keep must be at least 1")
    ids = releases.list_releases(layout)
    current = releases.current_release(layout)
    return [rid for rid in ids[: max(len(ids) - keep, 0)] if rid != current]


def prune(layout, keep, log=None):
    """Delete old releases so that at most ``keep`` remain (plus the live one if it is older).

    Returns the ids removed, oldest first.
    """
    doomed = prune_candidates(layout, keep)
    for rid in doomed:
        releases.remove_release(layout, rid)
        if log is not None:
            log.append("pruned", release=rid)
    return doomed


def incomplete_releases(layout):
    """Release directories without INFO_FILE: leftovers of interrupted deploys.

    The live release is never reported, even if it lost its info file.
    """
    current = releases.current_release(layout)
    found = []
    for rid in releases.list_releases(layout):
        if rid == current:
            continue
        if not os.path.isfile(os.path.join(layout.release_path(rid), releases.INFO_FILE)):
            found.append(rid)
    return found


def remove_incomplete(layout, log=None):
    """Delete the directories incomplete_releases() reports. Returns their ids."""
    removed = []
    for rid in incomplete_releases(layout):
        releases.remove_release(layout, rid)
        removed.append(rid)
        if log is not None:
            log.append("removed_incomplete", release=rid)
    return removed
