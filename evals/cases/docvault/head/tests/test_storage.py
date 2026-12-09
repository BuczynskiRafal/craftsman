import os
import unittest

from docvault import storage
from docvault.errors import BadRequest, NotFound

from .support import TempDirTestCase


class SafeJoinTest(TempDirTestCase):
    def test_inside_root(self):
        self.assertEqual(storage.safe_join(self.root, "a", "b.txt"), os.path.join(os.path.realpath(self.root), "a", "b.txt"))
        self.assertEqual(storage.safe_join(self.root), os.path.realpath(self.root))

    def test_escapes_are_rejected(self):
        for parts in (("..", "x"), ("a/../../x",), ("/etc/passwd",)):
            with self.assertRaises(BadRequest):
                storage.safe_join(self.root, *parts)

    def test_sibling_with_common_prefix_is_rejected(self):
        with self.assertRaises(BadRequest):
            storage.safe_join(os.path.join(self.root, "data"), "../data2/x")


class BlobStoreTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.store = storage.BlobStore(os.path.join(self.root, "blobs"))

    def test_put_read_dedup(self):
        key = self.store.put(b"hello")
        self.assertEqual(self.store.put(b"hello"), key)
        self.assertEqual(self.store.read(key), b"hello")
        self.assertTrue(self.store.exists(key))
        self.assertEqual(list(self.store.iter_keys()), [key])

    def test_delete_and_missing(self):
        key = self.store.put(b"x")
        self.assertTrue(self.store.delete(key))
        self.assertFalse(self.store.delete(key))
        with self.assertRaises(NotFound):
            self.store.read(key)

    def test_keys_are_validated(self):
        for bad in ("../../etc/passwd", "ABC", ""):
            with self.assertRaises(BadRequest):
                self.store.path_for(bad)

    def test_no_temp_files_left(self):
        self.store.put(b"data")
        leftovers = [n for _, _, files in os.walk(self.store.root) for n in files if n.startswith(".tmp-")]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
