"""Shared paths: files and directories that outlive a release (uploads, .env, logs).

For every name in target.shared the release gets a relative symlink <release>/<name> ->
<root>/shared/<name>. If the shared copy does not exist yet, the release's own copy (if any)
is moved there first, so the first deploy seeds shared/ from the artifact.
"""

import os
import shutil

from .errors import ReleaseError
from .paths import safe_join


def link_shared(ctx, release_path):
    """Create the shared links of the target inside ``release_path``; return the names linked."""
    target, layout = ctx.target, ctx.layout
    linked = []
    for name in target.shared:
        shared_path = layout.shared_path(name)
        try:
            inside = safe_join(release_path, name)
        except ValueError as exc:
            raise ReleaseError(str(exc)) from None
        os.makedirs(os.path.dirname(shared_path), exist_ok=True)
        if not os.path.lexists(shared_path):
            if os.path.lexists(inside) and not os.path.islink(inside):
                shutil.move(inside, shared_path)
            else:
                os.makedirs(shared_path, exist_ok=True)
        if os.path.islink(inside) or os.path.isfile(inside):
            os.unlink(inside)
        elif os.path.isdir(inside):
            shutil.rmtree(inside)
        os.makedirs(os.path.dirname(inside), exist_ok=True)
        os.symlink(os.path.relpath(shared_path, os.path.dirname(inside)), inside)
        linked.append(name)
    return linked


def check_links(ctx, release_path):
    """Names in target.shared whose link in ``release_path`` is missing or wrong."""
    target, layout = ctx.target, ctx.layout
    broken = []
    for name in target.shared:
        inside = safe_join(release_path, name)
        if not os.path.islink(inside):
            broken.append(name)
            continue
        resolved = os.path.normpath(os.path.join(os.path.dirname(inside), os.readlink(inside)))
        if resolved != os.path.normpath(layout.shared_path(name)):
            broken.append(name)
    return broken
