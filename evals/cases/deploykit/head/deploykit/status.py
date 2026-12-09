"""'deploykit status': what is live on a target and how it got there."""

import os

from . import manifest, releases, shared, staging
from .clock import iso
from .context import context_for
from .formatting import human_duration, human_size, plural
from .locking import DeployLock


def target_status(target, clock=None):
    """A dict describing the state of ``target`` (see format_status for the fields)."""
    ctx = context_for(target, clock=clock)
    layout = ctx.layout
    current = releases.current_release(layout)
    ids = releases.list_releases(layout)
    info = releases.release_info(layout, current) if current else None
    log = ctx.log
    lock = DeployLock(layout.lock_path, ctx.clock, target.lock_stale_after)
    status = {
        "target": target.name,
        "root": layout.root,
        "current": current,
        "current_info": info,
        "releases": ids,
        "last_deploy": log.last("deploy"),
        "last_failure": log.last("deploy_failed"),
        "lock": lock.holder(),
        "staging_leftovers": staging.leftovers(layout),
        "broken_links": [],
    }
    if current and os.path.isdir(layout.release_path(current)):
        status["broken_links"] = shared.check_links(ctx, layout.release_path(current))
    return status


def format_status(status):
    lines = [f"target   {status['target']} ({status['root']})"]
    if status["current"] is None:
        lines.append("current  nothing deployed")
    else:
        info = status["current_info"] or {}
        detail = []
        if info.get("created_at"):
            detail.append(f"deployed {info['created_at']}")
        if info.get("user"):
            detail.append(f"by {info['user']}")
        if info.get("size") is not None:
            detail.append(human_size(info["size"]))
        lines.append(f"current  {status['current']}" + (f" ({', '.join(detail)})" if detail else ""))
        origin = manifest.summary(info)
        if origin:
            lines.append(f"from     {origin}")
        if info.get("activated_at"):
            lines.append(f"live     first activated {info['activated_at']}")
    lines.append(f"releases {plural(len(status['releases']), 'release')} on disk")
    last = status["last_deploy"]
    if last:
        lines.append(f"last     {last.get('release')} at {iso(last['at'])}, took {human_duration(last.get('duration'))}")
    failure = status["last_failure"]
    if failure and (not last or failure["at"] > last["at"]):
        lines.append(f"failed   {failure.get('release')} at {iso(failure['at'])}: {failure.get('error', '')[:80]}")
    if status["lock"]:
        lines.append(f"locked   by {status['lock'].get('owner')} since {iso(float(status['lock'].get('at') or 0))}")
    if status["staging_leftovers"]:
        lines.append(f"staging  {plural(len(status['staging_leftovers']), 'leftover directory', '')}")
    if status["broken_links"]:
        lines.append(f"shared   broken links: {', '.join(status['broken_links'])}")
    return "\n".join(lines)
