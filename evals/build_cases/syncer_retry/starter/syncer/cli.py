"""Command line: inspect an oplog file.

    python -m syncer.cli summary OPLOG.jsonl [--sync SYNC_ID]
    python -m syncer.cli log OPLOG.jsonl [--failed]
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence, TextIO

from .metrics import summarize
from .oplog import OpLog
from .report import render_log, render_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="syncer")
    sub = parser.add_subparsers(dest="command", required=True)
    p_sum = sub.add_parser("summary", help="summarize an oplog")
    p_sum.add_argument("oplog")
    p_sum.add_argument("--sync", dest="sync_id")
    p_log = sub.add_parser("log", help="print oplog records")
    p_log.add_argument("oplog")
    p_log.add_argument("--failed", action="store_true", help="only failed operations")
    return parser


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    try:
        log = OpLog.load(args.oplog)
    except ValueError as exc:
        print(f"error: {exc}", file=out)
        return 2
    if args.command == "summary":
        records = log.for_sync(args.sync_id) if args.sync_id else log.records
        if args.sync_id and not records:
            print(f"error: no records for {args.sync_id}", file=out)
            return 1
        print(render_summary(summarize(records)), file=out)
        return 0
    records = [r for r in log.records if r.status == "error"] if args.failed else log.records
    print(render_log(records), file=out)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
