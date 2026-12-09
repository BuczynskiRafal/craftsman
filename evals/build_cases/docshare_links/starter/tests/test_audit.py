import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from docshare import AuditLog, DocService, FrozenClock
from docshare import audit_report
from docshare.audit_report import AuditFormatError, parse_line

from tests.support import T0, world


class AuditLogTests(unittest.TestCase):
    def test_line_format(self) -> None:
        log = AuditLog()
        line = log.record(T0, "ws-1", "user:alice", "document.viewed", "document:doc-1", version=3)
        self.assertEqual(line, "2030-03-01T12:00:00Z\tws-1\tuser:alice\tdocument.viewed\tdocument:doc-1\tversion=3")

    def test_details_are_escaped_and_round_trip(self) -> None:
        log = AuditLog()
        line = log.record(T0, "ws-1", "user:a", "document.renamed", "document:d", title="a;b=c\td\\e\nf")
        entry = parse_line(line)
        self.assertEqual(entry.details, {"title": "a;b=c\td\\e\nf"})
        self.assertEqual(len(line.split("\t")), 6)

    def test_none_details_are_dropped(self) -> None:
        line = AuditLog().record(T0, "ws-1", "user:a", "grant.added", "document:d", user="x", role=None)
        self.assertTrue(line.endswith("\tuser=x"))

    def test_rejects_malformed_action_target_actor(self) -> None:
        log = AuditLog()
        with self.assertRaises(ValueError):
            log.record(T0, "ws-1", "user:a", "Viewed", "document:d")
        with self.assertRaises(ValueError):
            log.record(T0, "ws-1", "user:a", "document.viewed", "doc-1")
        with self.assertRaises(ValueError):
            log.record(T0, "ws-1", "alice", "document.viewed", "document:d")

    def test_file_backed_log_appends(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.log"
            log = AuditLog(path)
            log.record(T0, "ws-1", "user:a", "workspace.created", "workspace:ws-1")
            log.record(T0, "ws-1", "user:a", "workspace.renamed", "workspace:ws-1", name="X")
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)
            self.assertEqual(len(AuditLog(path)), 2)


class AuditReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_parse_rejects_bad_lines(self) -> None:
        for bad in ("too\tfew", "2030-01-01T00:00:00\tws\tuser:a\tx.y\tdocument:d\t", "2030-01-01T00:00:00Z\tws\tuser:a\txy\tdocument:d\t"):
            with self.assertRaises(AuditFormatError):
                parse_line(bad)

    def test_every_document_change_is_on_the_timeline(self) -> None:
        ws, doc = self.w.ws, self.w.doc
        self.w.clock.advance(minutes=1)
        self.svc.update_document("user:bob", ws, doc, "v2")
        self.w.clock.advance(minutes=1)
        self.svc.add_comment("user:dave", ws, doc, "nice")
        self.svc.grant_document_access("user:bob", ws, doc, "guest", "viewer")
        self.svc.get_document("user:guest", ws, doc)
        self.svc.revoke_document_access("user:bob", ws, doc, "guest")
        self.svc.delete_document("user:alice", ws, doc)
        actions = [e.action for e in audit_report.document_timeline(self.svc.audit.lines(), ws, doc)]
        self.assertEqual(
            actions,
            [
                "document.created",
                "document.updated",
                "comment.added",
                "grant.added",
                "document.viewed",
                "grant.revoked",
                "document.deleted",
            ],
        )

    def test_readers_of(self) -> None:
        for user in ("carol", "dave", "carol"):
            self.svc.get_document(f"user:{user}", self.w.ws, self.w.doc)
        self.assertEqual(audit_report.readers_of(self.svc.audit.lines(), self.w.ws, self.w.doc), ["user:carol", "user:dave"])

    def test_timeline_is_tenant_scoped(self) -> None:
        other = self.svc.create_workspace("alice", "Other").workspace_id
        self.svc.move_document("user:alice", self.w.ws, self.w.doc, other)
        self.svc.get_document("user:alice", other, self.w.doc)
        lines = self.svc.audit.lines()
        source = [e.action for e in audit_report.document_timeline(lines, self.w.ws, self.w.doc)]
        target = [e.action for e in audit_report.document_timeline(lines, other, self.w.doc)]
        self.assertEqual(source, ["document.created", "document.moved_out"])
        self.assertEqual(target, ["document.moved_in", "document.viewed"])

    def test_actor_summary_and_daily_counts(self) -> None:
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        self.w.clock.advance(days=1)
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        summary = audit_report.actor_summary(self.svc.audit.lines(), self.w.ws)
        self.assertEqual(summary["user:carol"], {"document.viewed": 2})
        self.assertEqual(summary["user:alice"]["member.added"], 3)
        days = audit_report.daily_counts(self.svc.audit.lines(), self.w.ws)
        self.assertEqual(days["2030-03-02"], 1)

    def test_timestamps_come_from_injected_clock(self) -> None:
        self.w.clock.advance(hours=5)
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        last = parse_line(self.svc.audit.lines()[-1])
        self.assertEqual(last.ts, T0 + timedelta(hours=5))

    def test_api_key_secret_never_logged(self) -> None:
        issued = self.svc.create_api_key("user:bob", self.w.ws)
        self.svc.revoke_api_key("user:bob", self.w.ws, issued.key_id)
        text = "\n".join(self.svc.audit.lines())
        self.assertNotIn(issued.secret, text)
        self.assertIn("fingerprint=", text)

    def test_render_timeline(self) -> None:
        entries = audit_report.document_timeline(self.svc.audit.lines(), self.w.ws, self.w.doc)
        text = audit_report.render_timeline(entries)
        self.assertIn("document.created", text)
        self.assertIn("title=Roadmap", text)


class CliTests(unittest.TestCase):
    def test_timeline_command(self) -> None:
        from docshare.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.log"
            svc = DocService(clock=FrozenClock(T0), audit_path=path)
            ws = svc.create_workspace("alice", "Acme").workspace_id
            doc = svc.create_document("user:alice", ws, "Plan", "x").document_id
            self.assertEqual(main(["timeline", str(path), ws, doc]), 0)
            path.write_text("garbage\n", encoding="utf-8")
            self.assertEqual(main(["actors", str(path), ws]), 2)


if __name__ == "__main__":
    unittest.main()
