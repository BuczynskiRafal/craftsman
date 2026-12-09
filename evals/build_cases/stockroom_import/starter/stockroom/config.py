"""Project-wide defaults.

``stockroom add`` and every other code path that creates items use these
defaults; keep them in one place.
"""

from __future__ import annotations

import os

DEFAULT_LOCATION = "MAIN"
DEFAULT_LOCATION_NAME = "Main warehouse"
DEFAULT_REORDER_LEVEL = 5
DEFAULT_LOCK_TIMEOUT = 5.0
STORE_ENV = "STOCKROOM_STORE"
DEFAULT_STORE_PATH = "stockroom.json"


def store_path_from_env(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    return os.environ.get(STORE_ENV, DEFAULT_STORE_PATH)
