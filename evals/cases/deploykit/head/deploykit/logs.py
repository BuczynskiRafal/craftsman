"""The deploy event log: <root>/logs/deploy.log, one JSON object per line.

Every record has "at" (epoch seconds, float) and "event". Durations are seconds as well. The
log is append-only and is the one file under the root that is not written atomically: a record
is a single write() of one line in append mode, and read() skips a torn last line.

Events written by deploykit itself:

    deploy_started  release, target, user, ref, source
    build           command
    hook            phase, command
    hook_failed     phase, command, error
    deploy          release, previous, duration, files, digest, user, ref
    deploy_failed   release, error, duration
    rollback        release, previous
    pruned          release
    removed_incomplete release
    health_failed   release, attempt, error
"""

import getpass
import json
import os

from .clock import Clock


def current_user():
    try:
        return getpass.getuser()
    except Exception:  # getpass raises whatever the platform lookup raises
        return "unknown"


class EventLog:
    def __init__(self, path, clock=None):
        self.path = path
        self.clock = clock or Clock()

    def append(self, event, **fields):
        record = {"at": self.clock.now(), "event": event}
        record.update(fields)
        line = json.dumps(record, sort_keys=True, default=str)
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return record

    def read(self):
        """Every well-formed record, oldest first."""
        records = []
        try:
            with open(self.path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(record, dict) and "event" in record:
                        records.append(record)
        except FileNotFoundError:
            pass
        return records

    def tail(self, count=20, event=None):
        records = [r for r in self.read() if event is None or r["event"] == event]
        return records[-count:] if count else records

    def last(self, event):
        found = self.tail(1, event=event)
        return found[0] if found else None


class MemoryLog(EventLog):
    """An EventLog that keeps records in memory (tests)."""

    def __init__(self, clock=None):
        super().__init__(path=None, clock=clock)
        self.records = []

    def append(self, event, **fields):
        record = {"at": self.clock.now(), "event": event}
        record.update(fields)
        self.records.append(record)
        return record

    def read(self):
        return list(self.records)
