"""Shared fixtures for the test-suite."""

from __future__ import annotations

from dataclasses import dataclass

from syncer import FakeClock, FakeServer, FakeSleeper, FakeTransport, Settings, SyncClient


@dataclass
class World:
    server: FakeServer
    clock: FakeClock
    sleeper: FakeSleeper
    client: SyncClient


def world(*, settings: Settings | None = None, latency_ms: int = 0, **server_kwargs: object) -> World:
    clock = FakeClock(start_ms=1_000)
    server = FakeServer(clock=clock, latency_ms=latency_ms, **server_kwargs)  # type: ignore[arg-type]
    sleeper = FakeSleeper(clock)
    client = SyncClient(FakeTransport(server), settings=settings, clock=clock, sleeper=sleeper)
    return World(server, clock, sleeper, client)
