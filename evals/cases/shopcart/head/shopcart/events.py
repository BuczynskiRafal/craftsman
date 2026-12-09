"""The event log.

Services append an event for every change a customer or staff member makes. Other parts of the
shop (reports, notifications) read the log instead of the store, so an event's ``data`` is a
public format: see ``docs/architecture.md`` for the fields of each event. Events are never
changed or deleted.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from shopcart.clock import Clock, iso

EVENT_NAMES = (
    "cart.created",
    "cart.item_added",
    "cart.item_changed",
    "cart.coupon_applied",
    "cart.discount_applied",
    "cart.discount_removed",
    "cart.abandoned",
    "order.placed",
    "order.paid",
    "order.shipped",
    "order.cancelled",
)


@dataclass(frozen=True)
class Event:
    seq: int
    name: str
    at: str
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"seq": self.seq, "name": self.name, "at": self.at, "data": self.data}

    @classmethod
    def from_dict(cls, row: dict) -> Event:
        return cls(int(row["seq"]), row["name"], row["at"], dict(row.get("data", {})))


class EventLog:
    """An in-memory event log; :class:`FileEventLog` also writes every event to disk."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self._events: list[Event] = []
        self._lock = threading.Lock()

    def append(self, name: str, **data) -> Event:
        if name not in EVENT_NAMES:
            raise ValueError(f"unknown event {name}")
        with self._lock:
            event = Event(len(self._events) + 1, name, iso(self.clock.now()), dict(data))
            self._write(event)
            self._events.append(event)
        return event

    def _write(self, event: Event) -> None:
        pass

    def all(self) -> list[Event]:
        return list(self._events)

    def named(self, name: str) -> Iterator[Event]:
        return (e for e in self._events if e.name == name)

    def since(self, seq: int) -> list[Event]:
        return [e for e in self._events if e.seq > seq]

    def __len__(self) -> int:
        return len(self._events)


class FileEventLog(EventLog):
    """Events as JSON lines, appended and flushed one by one."""

    def __init__(self, clock: Clock, path: Path) -> None:
        super().__init__(clock)
        self.path = Path(path)
        if self.path.exists():
            with self.path.open(encoding="utf-8") as fh:
                self._events = [Event.from_dict(json.loads(line)) for line in fh if line.strip()]

    def _write(self, event: Event) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict(), sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
