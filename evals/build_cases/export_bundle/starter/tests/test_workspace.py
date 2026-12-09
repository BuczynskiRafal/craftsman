from __future__ import annotations

from projkit import FrozenClock, LockTimeout, NotFound, Workspace
from projkit.locks import FileLock
from projkit.redact import REDACTED
from tests.support import T0, WorkspaceCase


class WorkspaceTests(WorkspaceCase):
    def test_sequential_ids_and_listing(self) -> None:
        a = self.ws.create_project("Beta")
        b = self.ws.create_project("alpha")
        self.assertEqual((a.id, b.id), ("p-000000000001", "p-000000000002"))
        self.assertEqual([p.id for p in self.ws.list_projects()], [b.id, a.id])

    def test_open_unknown(self) -> None:
        for bad in ("p-ffffffffffff", "../etc", "nope"):
            with self.subTest(bad=bad), self.assertRaises(NotFound):
                self.ws.open_project(bad)

    def test_delete(self) -> None:
        project = self.ws.create_project("P")
        self.ws.delete_project(project.id)
        self.assertEqual(self.ws.list_projects(), [])
        self.assertEqual(self.ws.audit.entries(action="project.delete")[0]["project_id"], project.id)

    def test_find_by_name_is_case_insensitive(self) -> None:
        project = self.ws.create_project("Field Notes")
        self.assertEqual([p.id for p in self.ws.find_by_name("field   notes")], [project.id])

    def test_staging_is_invisible_until_commit(self) -> None:
        from projkit.project import Project

        staging = self.ws.begin_staging()
        pid = self.ws.new_project_id()
        Project.initialize(staging, project_id=pid, name="Staged", clock=self.clock)
        self.assertEqual(self.ws.list_projects(), [])
        project = self.ws.commit_staged(staging, pid)
        self.assertEqual([p.id for p in self.ws.list_projects()], [project.id])
        self.assertFalse(staging.exists())

    def test_abort_staging_removes_everything(self) -> None:
        staging = self.ws.begin_staging()
        (staging / "notes").mkdir()
        (staging / "notes" / "x.md").write_text("x", encoding="utf-8")
        self.ws.abort_staging(staging)
        self.assertFalse(staging.exists())
        self.assertEqual(self.ws.list_projects(), [])

    def test_audit_redacts_details(self) -> None:
        self.ws.audit.record("project.settings", project_id="p-000000000001", password="hunter2", theme="dark")
        [entry] = self.ws.audit.entries()
        self.assertEqual(entry["details"], {"password": REDACTED, "theme": "dark"})
        self.assertEqual(entry["at"], "2031-05-04T08:30:00Z")
        self.assertNotIn("hunter2", (self.ws.internal / "audit.jsonl").read_text(encoding="utf-8"))

    def test_audit_rejects_unknown_action(self) -> None:
        with self.assertRaises(ValueError):
            self.ws.audit.record("project.explode")


class LockTests(WorkspaceCase):
    def test_lock_excludes_second_holder(self) -> None:
        path = self.tmp / "l"
        with FileLock(path, clock=self.clock):
            with self.assertRaises(LockTimeout):
                FileLock(path, clock=self.clock).acquire()
        FileLock(path, clock=self.clock).acquire()

    def test_stale_lock_is_broken(self) -> None:
        path = self.tmp / "l"
        FileLock(path, clock=FrozenClock(T0), stale_after=60).acquire()
        self.clock.advance(seconds=61)
        lock = FileLock(path, clock=self.clock, stale_after=60)
        lock.acquire()
        self.assertTrue(lock.held)

    def test_workspace_lock_blocks_create(self) -> None:
        with self.ws.lock():
            with self.assertRaises(LockTimeout):
                self.ws.create_project("P")
        Workspace(self.ws.root, clock=self.clock).create_project("P")
