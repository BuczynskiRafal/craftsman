"""Small operator CLI.

    python -m docshare.cli timeline <audit.log> <workspace_id> <document_id>
    python -m docshare.cli actors <audit.log> <workspace_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import audit_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docshare")
    sub = parser.add_subparsers(dest="cmd", required=True)
    tl = sub.add_parser("timeline")
    tl.add_argument("log")
    tl.add_argument("workspace")
    tl.add_argument("document")
    ac = sub.add_parser("actors")
    ac.add_argument("log")
    ac.add_argument("workspace")
    args = parser.parse_args(argv)
    lines = Path(args.log).read_text(encoding="utf-8").splitlines()
    try:
        if args.cmd == "timeline":
            print(audit_report.render_timeline(audit_report.document_timeline(lines, args.workspace, args.document)))
        else:
            print(json.dumps(audit_report.actor_summary(lines, args.workspace), indent=2, sort_keys=True))
    except audit_report.AuditFormatError as exc:
        print(f"corrupt audit log: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
