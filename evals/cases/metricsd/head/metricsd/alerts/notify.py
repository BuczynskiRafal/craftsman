"""Notifications: one text line per alert event."""

from __future__ import annotations

from typing import List, Sequence, TextIO

from ..model import format_key
from ..timeutil import format_timestamp
from .evaluator import AlertEvent


def format_event(event: AlertEvent) -> str:
    value = "-" if event.value is None else f"{event.value:g}"
    line = f"{event.status.upper()} [{event.severity}] {event.rule} {format_key(event.key)} value={value}"
    line += f" at {format_timestamp(event.at)}"
    if event.since is not None:
        line += f" (since {format_timestamp(event.since)})"
    if event.summary:
        line += f": {event.summary}"
    return line


class Notifier:
    """Writes events to a stream; silenced events are counted but not written."""

    def __init__(self, out: TextIO) -> None:
        self.out = out
        self.sent = 0
        self.suppressed = 0

    def send(self, events: Sequence[AlertEvent]) -> List[str]:
        lines = []
        for event in events:
            if event.silenced:
                self.suppressed += 1
                continue
            line = format_event(event)
            self.out.write(line + "\n")
            lines.append(line)
            self.sent += 1
        self.out.flush()
        return lines
