"""Command line interface: ``python -m projkit <command> ...``.

Every command takes the workspace directory as its first argument (except
``verify``). Commands print results to stdout and errors as a single
``error: ...`` line on stderr; the exit status is 0 on success, 1 for a
``ProjkitError`` and 2 for usage errors. Commands that change or export a
project record an audit entry through the workspace.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import doctor, exporters, importer, search, verify
from .errors import ProjkitError
from .workspace import Workspace


def _workspace(path: str) -> Workspace:
    return Workspace(Path(path))


def cmd_create(args: argparse.Namespace) -> int:
    project = _workspace(args.workspace).create_project(args.name)
    print(project.id)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    for project in _workspace(args.workspace).list_projects():
        print(f"{project.id}\t{project.name}")
    return 0


def cmd_add_note(args: argparse.Namespace) -> int:
    project = _workspace(args.workspace).open_project(args.project_id)
    text = Path(args.file).read_bytes().decode("utf-8")
    print(project.write_note(args.name, text))
    return 0


def cmd_export_json(args: argparse.Namespace) -> int:
    ws = _workspace(args.workspace)
    project = ws.open_project(args.project_id)
    dest = exporters.export_json(project, Path(args.dest))
    ws.audit.record("project.export", project_id=project.id, format="json-export", dest=str(dest))
    print(dest)
    return 0


def cmd_export_markdown(args: argparse.Namespace) -> int:
    ws = _workspace(args.workspace)
    project = ws.open_project(args.project_id)
    dest = exporters.export_markdown(project, Path(args.dest))
    ws.audit.record("project.export", project_id=project.id, format="markdown", dest=str(dest))
    print(dest)
    return 0


def cmd_import_json(args: argparse.Namespace) -> int:
    project = importer.import_json(_workspace(args.workspace), Path(args.source))
    print(project.id)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    project = _workspace(args.workspace).open_project(args.project_id)
    for hit in search.search(project, args.query):
        print(f"{hit.path}:{hit.line}: {hit.text}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    report = doctor.check_project(_workspace(args.workspace).open_project(args.project_id))
    for line in report.errors:
        print(f"error: {line}")
    for line in report.warnings:
        print(f"warning: {line}")
    return 0 if report.ok else 1


def cmd_verify(args: argparse.Namespace) -> int:
    report = verify.verify_artifact(Path(args.artifact))
    for problem in report.problems:
        print(f"problem: {problem}")
    print(f"{report.kind}: {'ok' if report.ok else 'FAILED'} ({report.files} files)")
    return 0 if report.ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="projkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="create a project")
    p.add_argument("workspace")
    p.add_argument("name")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("list", help="list projects")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("add-note", help="add or replace a note from a file")
    p.add_argument("workspace")
    p.add_argument("project_id")
    p.add_argument("name")
    p.add_argument("file")
    p.set_defaults(func=cmd_add_note)

    p = sub.add_parser("export-json", help="export a project as one JSON file")
    p.add_argument("workspace")
    p.add_argument("project_id")
    p.add_argument("dest")
    p.set_defaults(func=cmd_export_json)

    p = sub.add_parser("export-md", help="render a project as Markdown")
    p.add_argument("workspace")
    p.add_argument("project_id")
    p.add_argument("dest")
    p.set_defaults(func=cmd_export_markdown)

    p = sub.add_parser("import-json", help="import a JSON export as a new project")
    p.add_argument("workspace")
    p.add_argument("source")
    p.set_defaults(func=cmd_import_json)

    p = sub.add_parser("search", help="search notes")
    p.add_argument("workspace")
    p.add_argument("project_id")
    p.add_argument("query")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("doctor", help="check a project before sharing it")
    p.add_argument("workspace")
    p.add_argument("project_id")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("verify", help="verify an exported artifact")
    p.add_argument("artifact")
    p.set_defaults(func=cmd_verify)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    try:
        return int(args.func(args))
    except ProjkitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
