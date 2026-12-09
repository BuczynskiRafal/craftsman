"""Temporary build output.

A deploy assembles the new release in a fresh directory below <root>/.staging and moves it into
releases/ in one rename once it is complete. Whoever creates a staging directory removes it
again on every path, including errors; staged() does that for you.
"""

import contextlib
import os
import tempfile

from .fsutil import ensure_dir, remove_tree

PREFIX = "stage-"


def create(layout):
    """A new, empty staging directory of ``layout``."""
    ensure_dir(layout.staging_dir)
    return tempfile.mkdtemp(prefix=PREFIX, dir=layout.staging_dir)


def discard(path):
    """Remove a staging directory; it may already be gone (moved into releases/)."""
    remove_tree(path)


@contextlib.contextmanager
def staged(layout):
    """Yield a staging directory and remove whatever is left of it afterwards."""
    path = create(layout)
    try:
        yield path
    finally:
        if os.path.lexists(path):
            discard(path)


def leftovers(layout):
    """Staging directories that exist right now (normally none outside a running deploy)."""
    try:
        names = os.listdir(layout.staging_dir)
    except FileNotFoundError:
        return []
    return sorted(os.path.join(layout.staging_dir, n) for n in names if n.startswith(PREFIX))
