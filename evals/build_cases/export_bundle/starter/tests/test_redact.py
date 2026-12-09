from __future__ import annotations

import unittest

from projkit.redact import (
    REDACTED,
    find_secrets,
    is_secret_key,
    redact_settings,
    shareable_settings,
    strip_redacted,
)


class RedactTests(unittest.TestCase):
    def test_secret_keys(self) -> None:
        for key in ["password", "db_password", "apiToken", "API_KEY", "api-key", "client_secret",
                    "privateKey", "credentials", "sync.token", "passphrase"]:
            with self.subTest(key=key):
                self.assertTrue(is_secret_key(key))

    def test_non_secret_keys(self) -> None:
        for key in ["author", "theme", "keyboard", "tokenizer_lang", "monkey", "passing_grade", 3]:
            with self.subTest(key=key):
                self.assertFalse(is_secret_key(key))

    def test_redacts_nested_values_and_lists(self) -> None:
        settings = {
            "theme": "dark",
            "sync": {"endpoint": "https://x", "apiToken": "tok"},
            "plugins": [{"name": "a", "secret": {"nested": "s"}}],
        }
        out = redact_settings(settings)
        self.assertEqual(out["theme"], "dark")
        self.assertEqual(out["sync"], {"endpoint": "https://x", "apiToken": REDACTED})
        self.assertEqual(out["plugins"], [{"name": "a", "secret": REDACTED}])
        self.assertEqual(settings["sync"]["apiToken"], "tok", "input must not be modified")

    def test_empty_secret_values_are_kept(self) -> None:
        self.assertEqual(redact_settings({"password": ""}), {"password": ""})
        self.assertEqual(redact_settings({"password": None}), {"password": None})

    def test_strip_redacted(self) -> None:
        redacted = redact_settings({"theme": "dark", "token": "t", "sync": {"password": "p", "on": True}})
        self.assertEqual(strip_redacted(redacted), {"theme": "dark", "sync": {"on": True}})

    def test_shareable_settings_drop_the_local_block(self) -> None:
        settings = {"theme": "dark", "local": {"cache_dir": "/home/a"}, "sync": {"token": "t"}}
        self.assertEqual(shareable_settings(settings), {"theme": "dark", "sync": {"token": REDACTED}})
        self.assertIn("local", settings, "input must not be modified")

    def test_find_secrets(self) -> None:
        self.assertEqual(
            find_secrets({"a": {"token": "x"}, "b": [{"password": "y"}], "c": {"secret": REDACTED}}),
            ["a.token", "b[0].password"],
        )


if __name__ == "__main__":
    unittest.main()
