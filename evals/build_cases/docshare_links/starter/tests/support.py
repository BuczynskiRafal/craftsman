"""Shared fixtures for the test-suite."""

from __future__ import annotations

from datetime import datetime, timezone

from docshare import DocService, FrozenClock

T0 = datetime(2030, 3, 1, 12, 0, tzinfo=timezone.utc)


class World:
    """alice owns workspace A; bob edits, carol views, dave comments."""

    def __init__(self) -> None:
        self.clock = FrozenClock(T0)
        self.svc = DocService(clock=self.clock)
        self.ws = self.svc.create_workspace("alice", "Acme").workspace_id
        self.svc.add_member("user:alice", self.ws, "bob", "editor")
        self.svc.add_member("user:alice", self.ws, "carol", "viewer")
        self.svc.add_member("user:alice", self.ws, "dave", "commenter")
        self.doc = self.svc.create_document("user:bob", self.ws, "Roadmap", "ship docshare v2").document_id


def world() -> World:
    return World()
