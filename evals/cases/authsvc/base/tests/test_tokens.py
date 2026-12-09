import hashlib
import unittest

from authsvc import tokens


class TokensTest(unittest.TestCase):
    def test_generate_has_prefix_and_entropy(self):
        a, b = tokens.generate(tokens.SESSION), tokens.generate(tokens.SESSION)
        self.assertTrue(a.startswith("ses_"))
        self.assertNotEqual(a, b)
        self.assertGreater(len(a), 40)

    def test_unknown_prefix(self):
        with self.assertRaises(ValueError):
            tokens.generate("xx_")

    def test_digest_is_sha256_of_whole_token(self):
        self.assertEqual(tokens.digest("ak_abc"), hashlib.sha256(b"ak_abc").hexdigest())

    def test_kind_of(self):
        self.assertEqual(tokens.kind_of("rt_x"), "refresh_token")
        self.assertEqual(tokens.kind_of("ak_x"), "api_token")
        self.assertIsNone(tokens.kind_of("Bearer"))

    def test_mask(self):
        self.assertEqual(tokens.mask("ses_ABCDEFGH"), "ses_ABCD...")
        self.assertEqual(tokens.mask("whatever"), "***")


if __name__ == "__main__":
    unittest.main()
