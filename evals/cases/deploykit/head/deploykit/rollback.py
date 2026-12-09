"""Going back to an earlier release."""

from . import activation, releases
from .errors import ReleaseError


def rollback_target(layout, steps=1, to=None):
    """The id of the release a rollback would activate, without activating it."""
    ids = releases.list_releases(layout)
    current = releases.current_release(layout)
    if current is None:
        raise ReleaseError("nothing is deployed, nothing to roll back")
    if to is not None:
        if to not in ids:
            raise ReleaseError(f"no release {to}")
        if to == current:
            raise ReleaseError(f"release {to} is already live")
        return to
    if steps < 1:
        raise ReleaseError("steps must be at least 1")
    position = ids.index(current)
    if position - steps < 0:
        older = position
        raise ReleaseError(f"only {older} older release(s) available, cannot go back {steps}")
    return ids[position - steps]


def rollback(layout, steps=1, to=None, log=None):
    """Make an earlier release live again. Returns (previous id, new current id).

    Releases are never deleted by a rollback; the release that was live stays on disk and can
    be activated again with ``to=``.
    """
    current = releases.current_release(layout)
    chosen = rollback_target(layout, steps=steps, to=to)
    activation.activate(layout, chosen)
    if log is not None:
        log.append("rollback", release=chosen, previous=current)
    return current, chosen
