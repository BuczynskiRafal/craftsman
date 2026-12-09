"""Logging setup. Library modules only call ``logging.getLogger("jobrunner.<module>")``; only the
CLI configures handlers and levels."""

from __future__ import annotations

import logging
from typing import TextIO

FORMAT = "%(asctime)s %(levelname)-7s [%(threadName)s] %(name)s: %(message)s"


def level_for(verbosity: int) -> int:
    """0 -> WARNING, 1 -> INFO, 2 or more -> DEBUG."""
    if verbosity <= 0:
        return logging.WARNING
    if verbosity == 1:
        return logging.INFO
    return logging.DEBUG


def configure(verbosity: int, stream: TextIO) -> logging.Handler:
    """Send jobrunner's log records to ``stream``; returns the handler so callers can remove it."""
    logger = logging.getLogger("jobrunner")
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter(FORMAT))
    logger.addHandler(handler)
    logger.setLevel(level_for(verbosity))
    return handler


def unconfigure(handler: logging.Handler) -> None:
    logger = logging.getLogger("jobrunner")
    logger.removeHandler(handler)
    logger.setLevel(logging.NOTSET)
