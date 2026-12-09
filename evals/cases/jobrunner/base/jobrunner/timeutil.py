"""Formatting of timestamps and durations, and run ids."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from jobrunner.clock import Clock


def format_ts(epoch: float | None) -> str:
    """``2024-01-01T12:00:00Z`` (UTC, whole seconds); ``-`` for None."""
    if epoch is None:
        return "-"
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(text: str) -> float:
    """Inverse of :func:`format_ts`."""
    try:
        moment = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError(f"not a timestamp: {text!r}") from None
    return moment.replace(tzinfo=timezone.utc).timestamp()


def format_duration(seconds: float) -> str:
    """``0.4s``, ``12.0s``, ``3m05s``, ``2h01m``."""
    if seconds < 0:
        seconds = 0.0
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes}m{secs:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m"


def new_run_id(clock: Clock) -> str:
    """``YYYYmmddTHHMMSS-xxxx``: UTC start time plus 4 random hex digits."""
    stamp = datetime.fromtimestamp(clock.now(), tz=timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"{stamp}-{secrets.token_hex(2)}"
