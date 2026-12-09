import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from docshare import FrozenClock, NotFound, ValidationError
from docshare.clock import earliest, is_expired, isoformat_z, parse_iso_z, require_aware
from docshare.search import SearchIndex, tokenize
from docshare.storage import load_snapshot, save_snapshot

from tests.support import T0, world


class SearchIndexTests(unittest.TestCase):
    def test_tokenize_folds_accents_and_drops_stopwords(self) -> None:
        self.assertEqual(tokenize("The Café of Zürich"), ["cafe", "zurich"])

    def test_title_weighs_more(self) -> None:
        idx = SearchIndex()
        idx.index_document("ws", "d1", "Budget", "nothing")
        idx.index_document("ws", "d2", "Notes", "budget budget")
        self.assertEqual(idx.search("ws", "budget"), ["d1", "d2"])

    def test_all_terms_must_match(self) -> None:
        idx = SearchIndex()
        idx.index_document("ws", "d1", "Alpha", "beta")
        idx.index_document("ws", "d2", "Alpha", "gamma")
        self.assertEqual(idx.search("ws", "alpha beta"), ["d1"])
        self.assertEqual(idx.search("ws", "the"), [])

    def test_workspaces_are_separate(self) -> None:
        idx = SearchIndex()
        idx.index_document("a", "d1", "Shared word", "")
        self.assertEqual(idx.search("b", "shared"), [])
        idx.remove_document("d1")
        self.assertEqual(idx.search("a", "shared"), [])
        self.assertEqual(idx.indexed("a"), set())


class SnapshotTests(unittest.TestCase):
    def test_round_trip_keeps_everything(self) -> None:
        w = world()
        svc = w.svc
        svc.update_document("user:bob", w.ws, w.doc, "second")
        svc.add_comment("user:dave", w.ws, w.doc, "kept")
        svc.grant_document_access("user:bob", w.ws, w.doc, "guest", "viewer")
        issued = svc.create_api_key("user:bob", w.ws, expires_at=T0 + timedelta(days=1))
        with tempfile.TemporaryDirectory() as tmp:
            path = save_snapshot(svc, Path(tmp) / "snap.json")
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn(issued.secret, path.read_text(encoding="utf-8"))
            self.assertEqual(raw["format"], 1)
            loaded = load_snapshot(path, clock=FrozenClock(T0))
        self.assertEqual(loaded.get_document("user:carol", w.ws, w.doc).content, "second")
        self.assertEqual([c.body for c in loaded.list_comments("user:guest", w.ws, w.doc)], ["kept"])
        self.assertEqual(loaded.authenticate_api_key(issued.secret), issued.principal)
        self.assertEqual([d.document_id for d in loaded.search("user:bob", w.ws, "second")], [w.doc])
        self.assertEqual(loaded.audit.lines()[: len(svc.audit.lines())], svc.audit.lines())
        # id counters continue instead of reusing ids
        new_doc = loaded.create_document("user:bob", w.ws, "Next", "").document_id
        self.assertNotEqual(new_doc, w.doc)
        self.assertNotIn(new_doc, svc.store.documents)

    def test_every_collection_is_written(self) -> None:
        w = world()
        with tempfile.TemporaryDirectory() as tmp:
            path = save_snapshot(w.svc, Path(tmp) / "snap.json")
            raw = json.loads(path.read_text(encoding="utf-8"))
        for name, _cls, _key in w.svc.store.COLLECTIONS:
            self.assertIn(name, raw)

    def test_atomic_write_leaves_no_temp_files(self) -> None:
        w = world()
        with tempfile.TemporaryDirectory() as tmp:
            save_snapshot(w.svc, Path(tmp) / "snap.json")
            save_snapshot(w.svc, Path(tmp) / "snap.json")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["snap.json"])

    def test_unknown_format_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snap.json"
            path.write_text('{"format": 99}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_snapshot(path)


class ClockTests(unittest.TestCase):
    def test_frozen_clock_advances(self) -> None:
        clock = FrozenClock(T0)
        self.assertEqual(clock.advance(minutes=90), T0 + timedelta(minutes=90))
        with self.assertRaises(ValueError):
            clock.advance(timedelta(seconds=-1))

    def test_frozen_clock_requires_aware(self) -> None:
        with self.assertRaises(ValidationError):
            FrozenClock(datetime(2030, 1, 1))

    def test_require_aware_normalizes(self) -> None:
        tz = timezone(timedelta(hours=-5))
        value = require_aware(datetime(2030, 3, 1, 7, 0, tzinfo=tz), "at")
        self.assertEqual(value, T0)
        self.assertIs(value.tzinfo, timezone.utc)
        with self.assertRaises(ValidationError):
            require_aware("2030-03-01", "at")

    def test_is_expired_boundary(self) -> None:
        self.assertFalse(is_expired(None, T0))
        self.assertFalse(is_expired(T0 + timedelta(microseconds=1), T0))
        self.assertTrue(is_expired(T0, T0))

    def test_earliest(self) -> None:
        self.assertIsNone(earliest(None, None))
        self.assertEqual(earliest(None, T0, T0 + timedelta(1)), T0)

    def test_iso_round_trip(self) -> None:
        text = isoformat_z(T0 + timedelta(microseconds=5))
        self.assertTrue(text.endswith("Z"))
        self.assertEqual(parse_iso_z(text), T0 + timedelta(microseconds=5))
        with self.assertRaises(ValueError):
            parse_iso_z("2030-03-01T12:00:00+00:00")


class WorkspaceTests(unittest.TestCase):
    def test_rename_and_archive(self) -> None:
        w = world()
        ws = w.svc.rename_workspace("user:alice", w.ws, "Acme  Corp")
        self.assertEqual((ws.name, ws.slug), ("Acme Corp", "acme-corp"))
        w.svc.archive_workspace("user:alice", w.ws)
        with self.assertRaises(NotFound):
            w.svc.store.get_workspace(w.ws)
        with self.assertRaises(NotFound):
            w.svc.search("user:alice", w.ws, "docshare")


if __name__ == "__main__":
    unittest.main()
