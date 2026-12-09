from __future__ import annotations

import contextlib
import io
from pathlib import Path

from projkit import Workspace
from projkit.cli import main
from tests.support import WorkspaceCase


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(WorkspaceCase):
    def test_create_list_add_note(self) -> None:
        root = str(self.tmp / "cli-ws")
        code, out, _ = run("create", root, "From CLI")
        self.assertEqual(code, 0)
        pid = out.strip()
        note = self.tmp / "n.md"
        note.write_bytes(b"# Hi\r\nthere\r\n")
        self.assertEqual(run("add-note", root, pid, "hi.md", str(note))[1].strip(), "notes/hi.md")
        code, out, _ = run("list", root)
        self.assertEqual(out, f"{pid}\tFrom CLI\n")
        self.assertEqual(Workspace(Path(root)).open_project(pid).read_bytes("notes/hi.md"), b"# Hi\r\nthere\r\n")

    def test_export_import_verify(self) -> None:
        project = self.sample_project()
        dest = self.tmp / "p.json"
        code, out, _ = run("export-json", str(self.ws.root), project.id, str(dest))
        self.assertEqual((code, out.strip()), (0, str(dest)))
        self.assertEqual(run("verify", str(dest))[1].splitlines()[-1], "json-export: ok (3 files)")
        code, out, _ = run("import-json", str(self.tmp / "other"), str(dest))
        self.assertEqual(code, 0)
        self.assertTrue(Workspace(self.tmp / "other").open_project(out.strip()).exists("assets/map.png"))
        self.assertEqual(len(self.ws.audit.entries(action="project.export")), 1)

    def test_errors_are_one_line(self) -> None:
        code, out, err = run("search", str(self.ws.root), "p-ffffffffffff", "x")
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error: "))
        self.assertEqual(err.count("\n"), 1)

    def test_usage_error(self) -> None:
        code, _, _ = run("nope")
        self.assertEqual(code, 2)

    def test_search_and_doctor(self) -> None:
        project = self.sample_project()
        code, out, _ = run("search", str(self.ws.root), project.id, "film")
        self.assertEqual(out, "notes/lists/todo.md:1: - buy film\n")
        code, out, _ = run("doctor", str(self.ws.root), project.id)
        self.assertEqual(code, 0)
        self.assertIn("warning: setting sync.api_token holds a secret", out)
