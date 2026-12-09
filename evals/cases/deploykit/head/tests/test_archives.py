import io
import os
import shutil
import tarfile
import tempfile
import unittest
import zipfile

from deploykit import archives, fsutil
from deploykit.errors import ArtifactError

FILES = {
    "app-1.0/app.py": b"print('hi')\n",
    "app-1.0/static/style.css": b"body {}\n",
    "app-1.0/bin/run": b"#!/bin/sh\n",
}


def make_tar(path, files, mode="w:gz", extra=None):
    with tarfile.open(path, mode) as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if "/bin/" in name else 0o644
            tf.addfile(info, io.BytesIO(data))
        for info in extra or ():
            tf.addfile(info)
    return path


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


class DetectTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(archives.detect_kind("a.tar.gz"), "tar")
        self.assertEqual(archives.detect_kind("A.TGZ"), "tar")
        self.assertEqual(archives.detect_kind("a.tar"), "tar")
        self.assertEqual(archives.detect_kind("a.zip"), "zip")
        with self.assertRaises(ArtifactError):
            archives.detect_kind("a.rar")


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.dest = os.path.join(self.tmp, "release")
        os.makedirs(self.dest)

    def test_tar_with_strip_components(self):
        path = make_tar(os.path.join(self.tmp, "app.tar.gz"), FILES)
        self.assertEqual(archives.extract(path, self.dest, strip_components=1), 3)
        self.assertEqual(fsutil.list_files(self.dest), ["app.py", "bin/run", "static/style.css"])
        self.assertTrue(os.access(os.path.join(self.dest, "bin", "run"), os.X_OK))

    def test_tar_without_strip(self):
        path = make_tar(os.path.join(self.tmp, "app.tar"), FILES, mode="w")
        archives.extract(path, self.dest)
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "app-1.0", "app.py")))

    def test_zip_with_strip_components(self):
        path = make_zip(os.path.join(self.tmp, "app.zip"), dict(FILES, **{"app-1.0/empty/": b""}))
        self.assertEqual(archives.extract(path, self.dest, strip_components=1), 3)
        self.assertEqual(fsutil.list_files(self.dest), ["app.py", "bin/run", "static/style.css"])
        self.assertTrue(os.path.isdir(os.path.join(self.dest, "empty")))

    def test_parent_references_are_refused(self):
        tar = make_tar(os.path.join(self.tmp, "bad.tar.gz"), {"../escape.txt": b"x"})
        with self.assertRaises(ArtifactError):
            archives.inspect(tar)
        zf = make_zip(os.path.join(self.tmp, "bad.zip"), {"a/../../escape.txt": b"x"})
        with self.assertRaises(ArtifactError):
            archives.inspect(zf)

    def test_absolute_names_are_refused(self):
        tar = make_tar(os.path.join(self.tmp, "abs.tar"), {"/tmp/escape.txt": b"x"}, mode="w")
        with self.assertRaises(ArtifactError):
            archives.inspect(tar)

    def test_inspect_refuses_links(self):
        link = tarfile.TarInfo("app-1.0/current")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc"
        path = make_tar(os.path.join(self.tmp, "link.tar.gz"), {}, extra=[link])
        with self.assertRaises(ArtifactError):
            archives.inspect(path)

    def test_creates_the_release_directory(self):
        path = make_tar(os.path.join(self.tmp, "app.tgz"), FILES)
        dest = os.path.join(self.tmp, "releases", "20260101000000")
        archives.extract(path, dest, strip_components=1)
        self.assertTrue(os.path.isfile(os.path.join(dest, "app.py")))

    def test_links_are_refused(self):
        link = tarfile.TarInfo("app-1.0/current")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc"
        path = make_tar(os.path.join(self.tmp, "link.tar.gz"), {}, extra=[link])
        with self.assertRaises(ArtifactError):
            archives.extract(path, self.dest, strip_components=1)

    def test_zip_links_are_refused(self):
        path = os.path.join(self.tmp, "link.zip")
        entry = zipfile.ZipInfo("app-1.0/current")
        entry.external_attr = (0o120777 << 16)
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr(entry, "/etc/passwd")
        with self.assertRaises(ArtifactError):
            archives.extract(path, self.dest, strip_components=1)
        self.assertFalse(os.path.lexists(os.path.join(self.dest, "current")))

    def test_corrupt_archive(self):
        path = os.path.join(self.tmp, "broken.tar.gz")
        with open(path, "wb") as fh:
            fh.write(b"not a tarball")
        with self.assertRaises(ArtifactError):
            archives.extract(path, self.dest)

    def test_inspect(self):
        path = make_tar(os.path.join(self.tmp, "app.tgz"), FILES)
        info = archives.inspect(path)
        self.assertEqual(info.kind, "tar")
        self.assertEqual(info.files, 3)
        self.assertEqual(info.size, sum(len(v) for v in FILES.values()))
        self.assertEqual(len(info.digest), 64)
        zinfo = archives.inspect(make_zip(os.path.join(self.tmp, "app.zip"), FILES))
        self.assertEqual(zinfo.files, 3)

    def test_inspect_counts_what_strip_keeps(self):
        files = dict(FILES, LICENSE=b"MIT\n")
        path = make_tar(os.path.join(self.tmp, "app.tgz"), files)
        self.assertEqual(archives.inspect(path).files, 4)
        self.assertEqual(archives.inspect(path, 1).files, 3)
        self.assertEqual(archives.extract(path, self.dest, 1), 3)
        zpath = make_zip(os.path.join(self.tmp, "app.zip"), files)
        self.assertEqual(archives.inspect(zpath, 1).files, 3)


if __name__ == "__main__":
    unittest.main()
