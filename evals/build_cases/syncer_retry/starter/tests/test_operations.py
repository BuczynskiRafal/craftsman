import unittest

from syncer import Append, Delete, Download, FakeServer, FakeTransport, Rename, Stat, Upload, ValidationError
from syncer.operations import OPERATION_TYPES


class OperationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = FakeServer()
        self.session = FakeTransport(self.server).open_session(connect_timeout_s=1.0)

    def test_idempotency_table(self) -> None:
        flags = {name: cls.idempotent for name, cls in OPERATION_TYPES.items()}
        self.assertEqual(
            flags,
            {"upload": True, "download": True, "delete": True, "stat": True, "rename": False, "append": False},
        )

    def test_paths_are_normalized(self) -> None:
        self.assertEqual(Upload("a//b", b"x").path, "/a/b")
        self.assertEqual(Rename("a", "b/").target, "/b")

    def test_validation(self) -> None:
        with self.assertRaises(ValidationError):
            Upload("/a", "text")  # type: ignore[arg-type]
        with self.assertRaises(ValidationError):
            Append("/a", b"")
        with self.assertRaises(ValidationError):
            Delete("/")
        with self.assertRaises(ValidationError):
            Rename("/a", "a")

    def test_apply_results(self) -> None:
        up = Upload("/f", b"abc").apply(self.session, 1.0)
        self.assertEqual((up.op, up.version, up.bytes_up), ("upload", 1, 3))
        down = Download("/f").apply(self.session, 1.0)
        self.assertEqual((down.data, down.bytes_down), (b"abc", 3))
        app = Append("/f", b"de").apply(self.session, 1.0)
        self.assertEqual((app.size, app.bytes_up), (5, 2))
        st = Stat("/f").apply(self.session, 1.0)
        self.assertEqual(st.size, 5)
        Rename("/f", "/g").apply(self.session, 1.0)
        Delete("/g").apply(self.session, 1.0)
        self.assertEqual(self.server.files, {})

    def test_describe_and_repr_hide_data(self) -> None:
        self.assertEqual(Rename("/a", "/b").describe(), "rename /a -> /b")
        self.assertEqual(Upload("/a", b"secret").describe(), "upload /a")
        self.assertNotIn("secret", repr(Upload("/a", b"secret")))
