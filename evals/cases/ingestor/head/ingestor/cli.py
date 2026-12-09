"""The ``ingestor`` command line.

Commands::

    ingestor run CONFIG [--report PATH] [--explain] [--resume] [--checkpoint-every N]
    ingestor checkpoint CONFIG [--clear]
    ingestor validate INPUT --schema SCHEMA [--format csv|jsonl] [--rejects PATH]
    ingestor profile INPUT [--format csv|jsonl] [--sample N] [--json]
    ingestor merge SNAPSHOT DELTA --key FIELD [--key FIELD ...] --out PATH
    ingestor jobs JOBSFILE
    ingestor transforms

Exit codes: 0 success, 1 the input has invalid records (``validate`` only), 2 an error.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence, TextIO

from . import __version__
from .checkpoint import clear_checkpoint, load_checkpoint
from .config import load_config
from .errors import ConfigError, IngestError
from .jobs import load_jobs, run_jobs, summary
from .merge import merge_files
from .pipeline import describe, run_pipeline
from .profile import profile_file
from .readers import ReaderOptions, RecordSource
from .schema import load_schema
from .transforms import REGISTRY
from .validate import validate_records
from .writers import dumps


def _positive(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ingestor", description="Read, clean and enrich CSV and JSON-lines data.")
    parser.add_argument("--version", action="version", version=f"ingestor {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run a configured pipeline")
    run.add_argument("config", help="pipeline configuration (JSON)")
    run.add_argument("--report", help="also write the run report to this JSON file")
    run.add_argument("--explain", action="store_true", help="print the stages and exit")
    run.add_argument("--resume", action="store_true", help="continue from the last checkpoint, if there is one")
    run.add_argument(
        "--checkpoint-every",
        type=_positive,
        metavar="N",
        help="save a checkpoint every N written records (needs a checkpoint section)",
    )
    run.add_argument("--no-stages", action="store_true", help="leave the per-stage statistics out of the report")

    ckpt = sub.add_parser("checkpoint", help="show or remove the checkpoint of a pipeline")
    ckpt.add_argument("config")
    ckpt.add_argument("--clear", action="store_true", help="remove the checkpoint")

    val = sub.add_parser("validate", help="check a file against a schema")
    val.add_argument("input")
    val.add_argument("--schema", required=True)
    val.add_argument("--format", choices=["csv", "jsonl"])
    val.add_argument("--rejects", help="write the rejected records to this JSON-lines file")

    prof = sub.add_parser("profile", help="print per-column statistics of a file")
    prof.add_argument("input")
    prof.add_argument("--format", choices=["csv", "jsonl"])
    prof.add_argument("--sample", type=_positive, help="profile only the first N records")
    prof.add_argument("--json", action="store_true", help="print the profile as JSON")

    merge = sub.add_parser("merge", help="apply a delta export onto a snapshot")
    merge.add_argument("snapshot")
    merge.add_argument("delta")
    merge.add_argument("--key", action="append", required=True, help="key field (repeatable)")
    merge.add_argument("--out", required=True)
    merge.add_argument("--format", choices=["csv", "jsonl"])

    jobs = sub.add_parser("jobs", help="run the pipelines of a jobs file")
    jobs.add_argument("jobsfile")

    sub.add_parser("transforms", help="list the available transforms")
    return parser


def cmd_run(args: argparse.Namespace, out: TextIO) -> int:
    config = load_config(args.config)
    if args.report:
        config = replace(config, report=replace(config.report, path=Path(args.report)))
    if args.no_stages:
        config = replace(config, report=replace(config.report, stages=False))
    if args.checkpoint_every:
        if config.checkpoint is None:
            raise ConfigError("--checkpoint-every needs a 'checkpoint' section in the configuration")
        config = replace(config, checkpoint=replace(config.checkpoint, every=args.checkpoint_every))
    if args.explain:
        print(describe(config), file=out)
        return 0
    report = run_pipeline(config, resume=args.resume)
    print(report.format_text(), file=out)
    return 2 if report.failed else 0


def cmd_checkpoint(args: argparse.Namespace, out: TextIO) -> int:
    config = load_config(args.config)
    if config.checkpoint is None:
        raise ConfigError(f"{args.config} has no 'checkpoint' section")
    if args.clear:
        clear_checkpoint(config.checkpoint.path)
        print(f"removed {config.checkpoint.path}", file=out)
        return 0
    checkpoint = load_checkpoint(config.checkpoint.path)
    if checkpoint is None:
        print("no checkpoint", file=out)
        return 0
    print(
        f"input {checkpoint.input_path}: offset {checkpoint.offset}, "
        f"{checkpoint.written} written, {checkpoint.rejected} rejected",
        file=out,
    )
    return 0


def cmd_validate(args: argparse.Namespace, out: TextIO) -> int:
    schema = load_schema(args.schema)
    with RecordSource(args.input, args.format, ReaderOptions()) as source:
        result = validate_records(source, schema)
    for reject in result.rejects:
        print(f"record {reject.index}: {'; '.join(reject.errors)}", file=out)
    if args.rejects:
        with open(args.rejects, "w", encoding="utf-8") as handle:
            for reject in result.rejects:
                handle.write(dumps(reject.to_dict()) + "\n")
    print(f"{len(result.valid)} valid, {len(result.rejects)} invalid", file=out)
    return 1 if result.rejects else 0


def cmd_profile(args: argparse.Namespace, out: TextIO) -> int:
    profile = profile_file(args.input, args.format, sample=args.sample)
    if args.json:
        print(json.dumps(profile.to_dict(), indent=2), file=out)
    else:
        print(profile.format_text(), file=out)
    return 0


def cmd_merge(args: argparse.Namespace, out: TextIO) -> int:
    written = merge_files(args.snapshot, args.delta, args.out, args.key, fmt=args.format)
    print(f"{written} records written to {args.out}", file=out)
    return 0


def cmd_jobs(args: argparse.Namespace, out: TextIO) -> int:
    results = run_jobs(load_jobs(args.jobsfile))
    print(summary(results), file=out)
    return 0 if all(r.status == "ok" for r in results) else 2


def cmd_transforms(args: argparse.Namespace, out: TextIO) -> int:
    for op in sorted(REGISTRY):
        doc = (REGISTRY[op].__doc__ or "").strip().splitlines()
        print(f"{op:<14} {doc[0] if doc else ''}", file=out)
    return 0


COMMANDS = {
    "run": cmd_run,
    "checkpoint": cmd_checkpoint,
    "validate": cmd_validate,
    "profile": cmd_profile,
    "merge": cmd_merge,
    "jobs": cmd_jobs,
    "transforms": cmd_transforms,
}


def main(argv: Sequence[str] | None = None, out: TextIO | None = None, err: TextIO | None = None) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args, out)
    except IngestError as exc:
        print(f"ingestor: error: {exc}", file=err)
        return 2
