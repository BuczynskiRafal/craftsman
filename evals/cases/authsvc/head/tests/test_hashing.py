import unittest

from authsvc import hashing


class HashingTest(unittest.TestCase):
    def test_verify(self):
        encoded = hashing.hash_password("s3cret-password", 1000)
        self.assertTrue(encoded.startswith("pbkdf2$2$1000$"))
        self.assertTrue(hashing.verify_password("s3cret-password", encoded))
        self.assertFalse(hashing.verify_password("s3cret-passwore", encoded))

    def test_salted(self):
        self.assertNotEqual(hashing.hash_password("x" * 12, 1000), hashing.hash_password("x" * 12, 1000))

    def test_old_version_still_verifies_and_needs_rehash(self):
        old = hashing.hash_password("legacy-password", 1000, version=1)
        self.assertTrue(hashing.verify_password("legacy-password", old))
        self.assertTrue(hashing.needs_rehash(old, 1000))

    def test_needs_rehash_on_fewer_iterations(self):
        encoded = hashing.hash_password("pw-pw-pw-pw", 1000)
        self.assertFalse(hashing.needs_rehash(encoded, 1000))
        self.assertTrue(hashing.needs_rehash(encoded, 2000))

    def test_garbage(self):
        self.assertFalse(hashing.verify_password("x", "md5$abc"))
        self.assertTrue(hashing.needs_rehash("md5$abc", 1000))
        with self.assertRaises(ValueError):
            hashing.parse("pbkdf2$9$1$AA$AA")


if __name__ == "__main__":
    unittest.main()
