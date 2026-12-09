"""Test helpers: an App on temporary directories with a fixed clock."""

from __future__ import annotations

import base64
import os
import tempfile
import unittest

from docvault import users
from docvault.app import App
from docvault.clock import FixedClock
from docvault.config import Config

PASSWORD = "correct horse battery"


def make_config(root: str, **overrides) -> Config:
    values = {
        "storage_root": os.path.join(root, "blobs"),
        "export_root": os.path.join(root, "exports"),
        "password_iterations": 1000,
    }
    values.update(overrides)
    return Config(**values)


class AppTestCase(unittest.TestCase):
    """Base class for tests that go through ``App.handle``."""

    config_overrides: dict = {}

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.clock = FixedClock()
        self.config = make_config(self.root, **self.config_overrides)
        self.app = App(self.config, self.clock)
        self.conn = self.app.conn

    def tearDown(self) -> None:
        self.app.close()
        self._tmp.cleanup()

    def make_user(self, email: str, name: str | None = None, *, is_admin: bool = False):
        return users.create_user(
            self.conn, self.clock, email, name or email.split("@")[0].title(), PASSWORD,
            is_admin=is_admin, iterations=1000,
        )

    def login(self, email: str, password: str = PASSWORD) -> str:
        response = self.call("POST", "/login", body={"email": email, "password": password})
        self.assertEqual(response["status"], 200, response)
        return response["body"]["token"]

    def user_and_token(self, email: str, *, is_admin: bool = False):
        user = self.make_user(email, is_admin=is_admin)
        return user, self.login(email)

    def call(self, method: str, path: str, token: str | None = None, *, body=None, query=None) -> dict:
        request = {"method": method, "path": path, "headers": {}, "query": query or {}, "body": body}
        if token:
            request["headers"]["Authorization"] = f"Bearer {token}"
        return self.app.handle(request)

    def ok(self, method: str, path: str, token: str | None = None, *, status: int = 200, **kwargs):
        response = self.call(method, path, token, **kwargs)
        self.assertEqual(response["status"], status, response)
        return response["body"]

    def make_doc(self, token: str, title: str, body: str = "", **fields) -> dict:
        return self.ok("POST", "/docs", token, status=201, body={"title": title, "body": body, **fields})

    def upload(self, token: str, document_id: int, filename: str, content: bytes, **fields) -> dict:
        payload = {"filename": filename, "content_base64": base64.b64encode(content).decode("ascii"), **fields}
        return self.call("POST", f"/docs/{document_id}/attachments", token, body=payload)


class TempDirTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name

    def tearDown(self) -> None:
        self._tmp.cleanup()


class RepoTestCase(unittest.TestCase):
    """Base class for repository tests on an in-memory database."""

    def setUp(self) -> None:
        from docvault import db, schema
        from docvault.cache import TTLCache

        self.clock = FixedClock()
        self.conn = db.connect()
        schema.migrate(self.conn)
        self.cache = TTLCache(self.clock, ttl=300)

    def tearDown(self) -> None:
        self.conn.close()

    def user(self, email: str, *, is_admin: bool = False):
        return users.create_user(
            self.conn, self.clock, email, email.split("@")[0].title(), PASSWORD, is_admin=is_admin, iterations=1000
        )
