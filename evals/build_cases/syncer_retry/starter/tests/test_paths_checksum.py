import unittest

from syncer import ValidationError
from syncer.checksum import EMPTY, same_content, sha256_hex
from syncer.paths import is_within, join, normalize_remote_path, parent_of


class PathTests(unittest.TestCase):
    def test_normalizes(self) -> None:
        self.assertEqual(normalize_remote_path("a/b.txt"), "/a/b.txt")
        self.assertEqual(normalize_remote_path("//a///b/"), "/a/b")
        self.assertEqual(normalize_remote_path("\\a\\b"), "/a/b")
        self.assertEqual(normalize_remote_path("/"), "/")
        self.assertEqual(normalize_remote_path("  /x  "), "/x")

    def test_nfc(self) -> None:
        decomposed = "/café.txt"
        self.assertEqual(normalize_remote_path(decomposed), "/café.txt")

    def test_rejects(self) -> None:
        for bad in ("", "   ", "/a/../b", "./a", "/a\x00b", "/a\nb", "/" + "x" * 2000):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                normalize_remote_path(bad)
        with self.assertRaises(ValidationError):
            normalize_remote_path(5)  # type: ignore[arg-type]

    def test_parent_and_join(self) -> None:
        self.assertEqual(parent_of("/a/b/c"), "/a/b")
        self.assertEqual(parent_of("/a"), "/")
        self.assertEqual(parent_of("/"), "/")
        self.assertEqual(join("/a", "b", "c.txt"), "/a/b/c.txt")

    def test_is_within_is_segment_wise(self) -> None:
        self.assertTrue(is_within("/docs/a", "/docs"))
        self.assertTrue(is_within("/docs", "/docs"))
        self.assertFalse(is_within("/docs2/a", "/docs"))
        self.assertTrue(is_within("/anything", "/"))


class ChecksumTests(unittest.TestCase):
    def test_sha256(self) -> None:
        self.assertEqual(sha256_hex(b""), EMPTY)
        self.assertEqual(len(sha256_hex(b"abc")), 64)
        with self.assertRaises(TypeError):
            sha256_hex("abc")  # type: ignore[arg-type]

    def test_same_content(self) -> None:
        self.assertTrue(same_content(b"abc", sha256_hex(b"abc")))
        self.assertFalse(same_content(b"abc", sha256_hex(b"abd")))
        self.assertFalse(same_content(b"abc", None))
