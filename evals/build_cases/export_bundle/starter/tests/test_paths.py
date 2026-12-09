from __future__ import annotations

import os
import shutil
import tempfile
import unittest
import unicodedata
from pathlib import Path

from projkit import UnsafePath
from projkit.paths import confine, is_internal, normalize_rel, relative_to_root


class NormalizeRelTests(unittest.TestCase):
    def test_accepts_plain_relative_paths(self) -> None:
        self.assertEqual(normalize_rel("notes/a.md"), "notes/a.md")
        self.assertEqual(normalize_rel("assets/deep/er/x.bin"), "assets/deep/er/x.bin")

    def test_nfc_normalizes(self) -> None:
        nfd = unicodedata.normalize("NFD", "notes/café.md")
        self.assertEqual(normalize_rel(nfd), "notes/café.md")

    def test_rejects_unsafe_forms(self) -> None:
        for bad in ["", "/etc/passwd", "C:/x", "a/../b", "../a", "a//b", "./a", "a/", "a\\b", "a\x00b",
                    "project.json", ".projkit/lock"]:
            with self.subTest(bad=bad), self.assertRaises(UnsafePath):
                normalize_rel(bad)

    def test_rejects_non_strings(self) -> None:
        with self.assertRaises(UnsafePath):
            normalize_rel(None)  # type: ignore[arg-type]

    def test_is_internal(self) -> None:
        self.assertTrue(is_internal("project.json"))
        self.assertTrue(is_internal(".projkit/lock"))
        self.assertFalse(is_internal("notes/project.json"))


class ConfineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "root"
        (self.root / "notes").mkdir(parents=True)

    def test_returns_joined_path(self) -> None:
        self.assertEqual(confine(self.root, "notes/a.md"), self.root / "notes" / "a.md")

    def test_rejects_traversal(self) -> None:
        with self.assertRaises(UnsafePath):
            confine(self.root, "notes/../../x")

    def test_rejects_symlink_escape(self) -> None:
        outside = self.tmp / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        os.symlink(outside, self.root / "notes" / "link.md")
        with self.assertRaises(UnsafePath):
            confine(self.root, "notes/link.md")

    def test_allows_symlink_inside(self) -> None:
        target = self.root / "notes" / "real.md"
        target.write_text("x", encoding="utf-8")
        os.symlink(target, self.root / "notes" / "alias.md")
        self.assertEqual(confine(self.root, "notes/alias.md"), self.root / "notes" / "alias.md")

    def test_relative_to_root(self) -> None:
        self.assertEqual(relative_to_root(self.root, self.root / "notes" / "a.md"), "notes/a.md")


if __name__ == "__main__":
    unittest.main()
