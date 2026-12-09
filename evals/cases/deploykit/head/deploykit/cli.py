"""Command line interface: ``deploykit [--config FILE] COMMAND [TARGET] ...``."""

import argparse
import os
import sys

from . import __version__, activation, cleanup, config, manifest, plugins, releases, rollback, status
from .clock import Clock, iso
from .context import DeployOptions, context_for
from .deploy import Deployer
from .errors import DeployError
from .formatting import human_size, plural, table
from .history import format_history, records
from .locking import DeployLock
from .logs import EventLog


def build_parser():
    parser = argparse.ArgumentParser(prog="deploykit", description="Release-directory deployments.")
    parser.add_argument("--version", action="version", version=f"deploykit {__version__}")
    parser.add_argument("--config", help="configuration file (default: $DEPLOYKIT_CONFIG or ./deploykit.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("targets", help="list the configured targets")

    show = sub.add_parser("show", help="show the configuration of a target")
    show.add_argument("target", nargs="?")

    dep = sub.add_parser("deploy", help="build the source (or unpack an archive) and make it the live release")
    dep.add_argument("target", nargs="?")
    dep.add_argument(
        "--artifact",
        metavar="ARCHIVE",
        help="deploy this .tar, .tar.gz, .tgz or .zip archive instead of building the source",
    )
    dep.add_argument("--ref", default="", help="the version being deployed, e.g. a branch or tag (recorded)")
    dep.add_argument("--message", default="", help="a note recorded in the manifest and the log")
    dep.add_argument(
        "--dry-run",
        action="store_true",
        help="print the plan (release, artifact, hooks, prunes) without running any command "
        "or writing anything under the target root",
    )

    rb = sub.add_parser("rollback", help="make an earlier release live again")
    rb.add_argument("target", nargs="?")
    group = rb.add_mutually_exclusive_group()
    group.add_argument("--steps", type=int, default=1, help="how many releases to go back (default: 1)")
    group.add_argument("--to", metavar="RELEASE", help="the release id to activate")

    rel = sub.add_parser("releases", help="list the releases of a target, newest first")
    rel.add_argument("target", nargs="?")

    st = sub.add_parser("status", help="show what is live on a target")
    st.add_argument("target", nargs="?")

    pr = sub.add_parser("prune", help="delete old releases and leftovers of interrupted deploys")
    pr.add_argument("target", nargs="?")
    pr.add_argument("--keep", type=int, help="releases to keep (default: the target's keep_releases)")

    ret = sub.add_parser("retire", help="take the target offline: remove the current symlink, keep the releases")
    ret.add_argument("target", nargs="?")

    hist = sub.add_parser("history", help="show the deploy history of a target")
    hist.add_argument("target", nargs="?")
    hist.add_argument("--limit", type=int, default=20, help="entries to show (default: 20, 0 for all)")

    log = sub.add_parser("log", help="print the raw event log")
    log.add_argument("target", nargs="?")
    log.add_argument("--tail", type=int, default=20, help="number of records (default: 20, 0 for all)")
    return parser


def _cmd_targets(cfg, args, out, clock):
    for name in cfg.names():
        target = cfg.targets[name]
        current = releases.current_release(target.layout) or "-"
        print(f"{name}\t{target.root}\t{current}", file=out)
    return 0


def _cmd_show(cfg, args, out, clock):
    print(cfg.target(args.target).describe(), file=out)
    return 0


def _deploy_options(args):
    return DeployOptions(
        dry_run=args.dry_run,
        artifact=os.path.abspath(args.artifact) if args.artifact else None,
        ref=args.ref,
        message=args.message,
    )


def _cmd_deploy(cfg, args, out, clock):
    target = cfg.target(args.target)
    registry = plugins.registry_for(target)
    options = _deploy_options(args)
    deployer = Deployer(target, clock=clock, hooks=registry, options=options)
    plan = deployer.plan()
    if options.dry_run:
        try:
            print(plan.describe(), file=out)
        finally:
            deployer.discard(plan)
        return 0
    result = deployer.execute(plan)
    print(f"deployed {target.name} release {result.release} ({plural(result.plan.files, 'file')})", file=out)
    if result.pruned:
        print(f"pruned {', '.join(result.pruned)}", file=out)
    for failure in result.hook_failures:
        print(f"warning: post_deploy hook failed: {failure.error}", file=out)
    for event, name, exc in registry.errors:
        print(f"warning: {event} hook {name} failed: {exc}", file=out)
    return 0


def _cmd_rollback(cfg, args, out, clock):
    target = cfg.target(args.target)
    ctx = context_for(target, clock=clock)
    layout = ctx.layout
    registry = plugins.registry_for(target)
    with DeployLock(layout.lock_path, ctx.clock, target.lock_stale_after):
        previous, now_live = rollback.rollback(layout, steps=args.steps, to=args.to, log=ctx.log)
    registry.fire("post_rollback", **ctx.payload(now_live, previous=previous))
    print(f"rolled back {target.name} from {previous} to {now_live}", file=out)
    return 0


def _cmd_releases(cfg, args, out, clock):
    target = cfg.target(args.target)
    rows = []
    for rid, live, info in reversed(releases.describe(target.layout)):
        info = info or {}
        size = human_size(info["size"]) if info.get("size") is not None else "-"
        rows.append(
            (
                "*" if live else "",
                rid,
                info.get("created_at") or "incomplete",
                info.get("user") or "",
                size,
                manifest.summary(info) if info else "",
            )
        )
    if not rows:
        print("no releases", file=out)
    else:
        print(table(rows, headers=("", "release", "created", "user", "size", "from")), file=out)
    return 0


def _cmd_status(cfg, args, out, clock):
    target = cfg.target(args.target)
    print(status.format_status(status.target_status(target, clock)), file=out)
    return 0


def _cmd_prune(cfg, args, out, clock):
    target = cfg.target(args.target)
    layout = target.layout
    keep = args.keep if args.keep is not None else target.keep_releases
    log = EventLog(layout.log_file, clock)
    with DeployLock(layout.lock_path, clock, target.lock_stale_after):
        leftovers = cleanup.remove_incomplete(layout, log)
        removed = cleanup.prune(layout, keep, log)
    for rid in leftovers:
        print(f"removed incomplete {rid}", file=out)
    for rid in removed:
        print(f"pruned {rid}", file=out)
    if not leftovers and not removed:
        print("nothing to prune", file=out)
    return 0


def _cmd_retire(cfg, args, out, clock):
    target = cfg.target(args.target)
    layout = target.layout
    log = EventLog(layout.log_file, clock)
    with DeployLock(layout.lock_path, clock, target.lock_stale_after):
        previous = releases.current_release(layout)
        removed = activation.deactivate(layout)
    if removed:
        log.append("retired", release=previous)
        print(f"retired {target.name} (was {previous})", file=out)
    else:
        print(f"{target.name} is not live", file=out)
    return 0


def _cmd_history(cfg, args, out, clock):
    target = cfg.target(args.target)
    events = EventLog(target.layout.log_file, clock).read()
    print(format_history(records(events), limit=args.limit), file=out)
    return 0


def _cmd_log(cfg, args, out, clock):
    target = cfg.target(args.target)
    for record in EventLog(target.layout.log_file, clock).tail(args.tail):
        fields = " ".join(f"{k}={record[k]}" for k in sorted(record) if k not in ("at", "event"))
        print(f"{iso(record['at'])} {record['event']} {fields}".rstrip(), file=out)
    return 0


COMMANDS = {
    "targets": _cmd_targets,
    "show": _cmd_show,
    "deploy": _cmd_deploy,
    "rollback": _cmd_rollback,
    "releases": _cmd_releases,
    "status": _cmd_status,
    "prune": _cmd_prune,
    "retire": _cmd_retire,
    "history": _cmd_history,
    "log": _cmd_log,
}


def main(argv=None, out=None, err=None, clock=None):
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    try:
        cfg = config.load(args.config)
        return COMMANDS[args.command](cfg, args, out, clock or Clock())
    except DeployError as exc:
        print(f"deploykit: {exc}", file=err)
        return 1
