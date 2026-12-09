import hashlib
import unittest

from authsvc import tokens
from authsvc.errors import InvalidToken


class TokensTest(unittest.TestCase):
    def test_generate_has_prefix_and_entropy(self):
        a, b = tokens.generate(tokens.SESSION), tokens.generate(tokens.SESSION)
        self.assertTrue(a.startswith("ses_"))
        self.assertNotEqual(a, b)
        self.assertGreater(len(a), 40)

    def test_unknown_prefix(self):
        with self.assertRaises(ValueError):
            tokens.generate("xx_")

    def test_hash_token_is_sha256_of_value(self):
        self.assertEqual(tokens.hash_token("ak_abc"), hashlib.sha256(b"ak_abc").hexdigest())

    def test_kind_of(self):
        self.assertEqual(tokens.kind_of("rt_x"), "refresh_token")
        self.assertEqual(tokens.kind_of("ak_x"), "api_token")
        self.assertIsNone(tokens.kind_of("Bearer"))

    def test_mask(self):
        self.assertEqual(tokens.mask("ses_ABCDEFGH"), "ses_ABCD...")
        self.assertEqual(tokens.mask("whatever"), "***")

    def test_api_token_round_trip(self):
        secret = tokens.new_secret()
        self.assertNotIn(".", secret)
        token = tokens.format_api_token(42, secret)
        self.assertTrue(token.startswith("ak_42."))
        self.assertEqual(tokens.split_api_token(token), (42, secret))

    def test_split_legacy_api_token(self):
        legacy = tokens.generate(tokens.API)
        self.assertEqual(tokens.split_api_token(legacy), (None, legacy))

    def test_split_malformed(self):
        for bad in ("ak_x1.abc", "ak_12.", "ses_1.abc", "ak_\u00b2.abc", "ak_" + "9" * 19 + ".abc"):
            with self.assertRaises(InvalidToken, msg=bad):
                tokens.split_api_token(bad)

    def test_family_ids_are_unique(self):
        self.assertNotEqual(tokens.new_family_id(), tokens.new_family_id())


if __name__ == "__main__":
    unittest.main()
