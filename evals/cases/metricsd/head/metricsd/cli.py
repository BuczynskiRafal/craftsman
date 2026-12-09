"""Command line interface.

    metricsd [--config FILE] [--data FILE] COMMAND [ARGS...]

Commands: ingest, query, export, rollup, downsample, retention, alerts, report, run.

Times given on the command line (``--start``, ``--end``, ``--at``) are timestamps as
:func:`metricsd.timeutil.parse_timestamp` accepts them (ISO 8601, or seconds or milliseconds since
the epoch), or relative to the current time: ``now``, ``now-1h``, ``now+5m``.

Exit status: 0 on success; 1 when something was rejected or an alert is firing; 2 on a usage or
input error (the message is printed as ``error: ...``).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from typing import Callable, List, Optional, Sequence, TextIO

from . import persist
from .aggregate import AGGREGATIONS
from .alerts.evaluator import Evaluator
from .alerts.rules import load_rules
from .alerts.silences import read_silences
from .clock import Clock, SystemClock
from .config import Config, load_config
from .downsample import downsample
from .errors import MetricsError, ValidationError
from .exporters import get_exporter, jsonl, promtext
from .fmt import format_value, table
from .ingest import Ingestor
from .model import format_key
from .query.engine import QueryEngine
from .report import render, summarize
from .rollup import STATS, rollup_series
from .scheduler import Scheduler
from .store import SeriesStore
from .timeutil import format_timestamp, parse_duration, parse_time_arg


class Context:
    """What every command needs: configuration, clock, data file and output streams."""

    def __init__(
        self,
        args: argparse.Namespace,
        clock: Clock,
        stdout: TextIO,
        stderr: TextIO,
        sleep: Callable[[float], None],
    ) -> None:
        self.config: Config = load_config(args.config)
        self.data_path = args.data or self.config.data_path
        self.clock = clock
        self.stdout = stdout
        self.stderr = stderr
        self.sleep = sleep

    def load_store(self) -> SeriesStore:
        return persist.load(self.data_path)

    def save_store(self, store: SeriesStore) -> None:
        persist.save(store, self.data_path, saved_at=self.clock.now_ms())

    def time_arg(self, text: str) -> int:
        return parse_time_arg(text, self.clock.now_ms())

    def out(self, text: str) -> None:
        self.stdout.write(text + "\n")

    def err(self, text: str) -> None:
        self.stderr.write(text + "\n")


def _read_input(path: str) -> List[str]:
    if path == "-":
        return sys.stdin.read().splitlines()
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().splitlines()
    except OSError as exc:
        raise ValidationError(f"cannot read {path}: {exc}") from None


def cmd_ingest(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    max_age_ms = parse_duration(args.max_age) if args.max_age else ctx.config.max_age_ms
    ingestor = Ingestor(store, ctx.clock, max_age_ms=max_age_ms, max_future_ms=ctx.config.max_future_ms)
    lines = _read_input(args.file)
    if args.format == "line":
        report = ingestor.ingest_lines(lines)
    elif args.format == "jsonl":
        report = ingestor.ingest(jsonl.read_points(lines))
    else:
        report = ingestor.ingest(promtext.read_text(lines))
    ctx.save_store(store)
    for rejection in report.rejected:
        ctx.err(f"rejected: {rejection}")
    ctx.out(f"accepted {report.accepted}, rejected {len(report.rejected)}")
    return 1 if report.rejected else 0


def cmd_query(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    engine = QueryEngine(store)
    end = ctx.time_arg(args.end) if args.end else ctx.clock.time()
    for expr, results in zip(args.expr, engine.run_many(args.expr, end)):
        if args.json:
            ctx.out(
                json.dumps(
                    [{"series": format_key(r.key), "value": r.value, "ts": r.ts, "points": r.points} for r in results]
                )
            )
            continue
        if len(args.expr) > 1:
            ctx.out(f"# {expr}")
        for result in results:
            ctx.out(f"{format_key(result.key)} {format_value(result.value)}")
    return 0


def cmd_export(args: argparse.Namespace, ctx: Context) -> int:
    exporter = get_exporter(args.format)
    store = ctx.load_store()
    start_ms = ctx.time_arg(args.start) if args.start else None
    end_ms = ctx.time_arg(args.end) if args.end else None
    keys = store.keys(args.name) if args.name else store.keys()
    out = io.StringIO()
    if args.rollup:
        width_ms = parse_duration(args.rollup)
        if width_ms <= 0:
            raise ValidationError("--rollup must be a positive duration")
        rows = {key: rollup_series(store, key, width_ms, start_ms, end_ms) for key in keys}
        count = exporter.export_rollups(rows, out)
    else:
        count = exporter.export_points(store, out, keys, start_ms, end_ms)
    if args.out:
        persist.atomic_write_text(args.out, out.getvalue())
    else:
        ctx.stdout.write(out.getvalue())
    ctx.err(f"exported {count} lines")
    return 0


def cmd_rollup(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    width_ms = parse_duration(args.width)
    if width_ms <= 0:
        raise ValidationError("--width must be a positive duration")
    start_ms = ctx.time_arg(args.start) if args.start else None
    end_ms = ctx.time_arg(args.end) if args.end else None
    rows = []
    for key in store.keys(args.name) if args.name else store.keys():
        for row in rollup_series(store, key, width_ms, start_ms, end_ms):
            rows.append([format_key(key), format_timestamp(row.start), row.count, format_value(row.stat(args.stat))])
    ctx.out(table(["series", "bucket", "count", args.stat], rows, numeric=(2, 3)))
    return 0


def cmd_downsample(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    width_ms = parse_duration(args.width)
    if width_ms <= 0:
        raise ValidationError("--width must be a positive duration")
    cutoff_ms = ctx.clock.now_ms() - parse_duration(args.older_than)
    keys = store.keys(args.name) if args.name else None
    report = downsample(store, cutoff_ms, width_ms, args.agg, keys, dry_run=args.dry_run)
    if not args.dry_run:
        ctx.save_store(store)
    verb = "would replace" if args.dry_run else "replaced"
    ctx.out(
        f"{verb} {report.points_before} points of {report.series} series by {report.points_after}"
        f" (before {format_timestamp(report.cutoff)})"
    )
    return 0


def cmd_retention(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    policy = ctx.config.retention
    now_ms = ctx.clock.now_ms()
    if args.dry_run:
        ctx.out(f"would remove {policy.preview(store, now_ms)} points")
        return 0
    report = policy.apply(store, None, now_ms)
    ctx.save_store(store)
    ctx.out(f"removed {report.raw_removed} points older than {format_timestamp(report.raw_cutoff)}")
    return 0


def cmd_alerts(args: argparse.Namespace, ctx: Context) -> int:
    rules_path = args.rules or ctx.config.rules_path
    if not rules_path:
        raise ValidationError("no rules file: pass --rules or set alerts.rules in the configuration")
    rules = load_rules(rules_path)
    silences_path = args.silences or ctx.config.silences_path
    silences = read_silences(silences_path, warn=ctx.err) if silences_path else []
    store = ctx.load_store()
    at_ms = ctx.time_arg(args.at) if args.at else ctx.clock.now_ms()
    evaluator = Evaluator(QueryEngine(store))
    events = evaluator.evaluate(rules, at_ms, silences)
    firing = 0
    for event in events:
        mark = " (silenced)" if event.silenced else ""
        value = "-" if event.value is None else format_value(event.value)
        ctx.out(f"{event.status.upper()} {event.rule} {format_key(event.key)} {value}{mark}")
        if not event.silenced:
            firing += 1
    for inst in evaluator.tracker.pending():
        value = "-" if inst.value is None else format_value(inst.value)
        ctx.out(f"PENDING {inst.rule} {format_key(inst.key)} {value}")
    return 1 if firing else 0


def cmd_report(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    ctx.out(render(summarize(store, args.name), ctx.clock.now_ms()))
    return 0


def cmd_run(args: argparse.Namespace, ctx: Context) -> int:
    store = ctx.load_store()
    config = ctx.config
    if args.data:
        config = Config(**{**config.__dict__, "data_path": ctx.data_path})
    if config.alert_output:
        with open(config.alert_output, "a", encoding="utf-8") as out:
            Scheduler(config, store, ctx.clock, sleep=ctx.sleep, notify_out=out).run(args.ticks)
    else:
        Scheduler(config, store, ctx.clock, sleep=ctx.sleep, notify_out=ctx.stdout).run(args.ticks)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="metricsd", description="Collect, roll up and query metrics.")
    parser.add_argument("--config", help="configuration file (JSON)")
    parser.add_argument("--data", help="data file (overrides the configuration)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="ingest samples from a file ('-' for stdin)")
    p.add_argument("file")
    p.add_argument("--format", choices=["line", "jsonl", "prom"], default="line")
    p.add_argument("--max-age", help="reject samples older than this duration")
    p.set_defaults(handler=cmd_ingest)

    p = sub.add_parser("query", help="evaluate one or more queries")
    p.add_argument("expr", nargs="+")
    p.add_argument("--end", help="evaluation time (default: now)")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.set_defaults(handler=cmd_query)

    p = sub.add_parser("export", help="export points or rollups")
    p.add_argument("--format", choices=["jsonl", "prom"], default="jsonl")
    p.add_argument("--out", help="output file (default: standard output)")
    p.add_argument("--name", help="only this metric")
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--rollup", metavar="WIDTH", help="export rollup rows of this bucket width")
    p.set_defaults(handler=cmd_export)

    p = sub.add_parser("rollup", help="show rollup rows")
    p.add_argument("--width", required=True)
    p.add_argument("--name")
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--stat", choices=list(STATS), default="avg")
    p.set_defaults(handler=cmd_rollup)

    p = sub.add_parser("downsample", help="replace old raw points by one point per bucket")
    p.add_argument("--older-than", required=True, help="downsample points older than this duration")
    p.add_argument("--width", required=True, help="bucket width")
    p.add_argument("--agg", choices=sorted(AGGREGATIONS), default="avg")
    p.add_argument("--name", help="only this metric")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(handler=cmd_downsample)

    p = sub.add_parser("retention", help="apply the retention policy to the data file")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(handler=cmd_retention)

    p = sub.add_parser("alerts", help="evaluate alert rules once")
    p.add_argument("--rules")
    p.add_argument("--silences")
    p.add_argument("--at", help="evaluation time (default: now)")
    p.set_defaults(handler=cmd_alerts)

    p = sub.add_parser("report", help="summarise the data file")
    p.add_argument("--name")
    p.set_defaults(handler=cmd_report)

    p = sub.add_parser("run", help="run the daemon loop")
    p.add_argument("--ticks", type=int, help="stop after this many ticks")
    p.set_defaults(handler=cmd_run)
    return parser


def main(
    argv: Optional[Sequence[str]] = None,
    *,
    clock: Optional[Clock] = None,
    stdout: Optional[TextIO] = None,
    stderr: Optional[TextIO] = None,
    sleep: Optional[Callable[[float], None]] = None,
) -> int:
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr
    args = build_parser().parse_args(argv)
    try:
        ctx = Context(args, clock or SystemClock(), stdout, stderr, sleep or time.sleep)
        return int(args.handler(args, ctx))
    except MetricsError as exc:
        stderr.write(f"error: {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
