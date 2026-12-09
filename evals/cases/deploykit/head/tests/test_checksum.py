import os
import shutil
import tempfile
import unittest

from deploykit import checksum


class ChecksumTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, rel, data):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(data)

    def test_file_digest(self):
        self.write("a", "abc")
        self.assertEqual(
            checksum.file_digest(os.path.join(self.tmp, "a")),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_tree_digest_changes_with_name_and_content(self):
        self.write("x/a", "1")
        first = checksum.tree_digest(self.tmp)
        os.rename(os.path.join(self.tmp, "x", "a"), os.path.join(self.tmp, "x", "b"))
        second = checksum.tree_digest(self.tmp)
        self.assertNotEqual(first, second)
        self.write("x/b", "2")
        self.assertNotEqual(second, checksum.tree_digest(self.tmp))

    def test_symlink_differs_from_file(self):
        self.write("t", "same")
        self.write("f", "t")
        first = checksum.tree_digest(self.tmp)
        os.unlink(os.path.join(self.tmp, "f"))
        os.symlink("t", os.path.join(self.tmp, "f"))
        self.assertNotEqual(first, checksum.tree_digest(self.tmp))

    def test_short(self):
        self.assertEqual(checksum.short("abcdef0123456789"), "abcdef012345")


if __name__ == "__main__":
    unittest.main()
