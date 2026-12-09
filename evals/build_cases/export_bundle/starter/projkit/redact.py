"""Redaction of secrets in project settings.

Project settings routinely hold credentials: sync tokens, database passwords,
plugin API keys. They are fine in ``project.json`` on the user's own machine,
but must not leave it. The audit log (shipped to support on request) passes
its details through :func:`redact_settings`.

Settings also have a machine-local block, ``settings["local"]`` (cache
directories, the device id, absolute paths on this machine), which only means
something on the machine that wrote it. What goes into an artifact is
:func:`shareable_settings`: the settings without ``local``, redacted.

A key is secret when one of its words (split on ``_``, ``-``, ``.``, spaces and
camelCase) is a secret word (``password``, ``token``, ``secret``, ...) or when
it ends in ``api key`` / ``private key``. The whole value under a secret key is
replaced with :data:`REDACTED`, whatever its type. Importers drop redacted
values with :func:`strip_redacted` so the user re-enters them on the new machine.
"""

from __future__ import annotations

import copy
import re
from typing import Any

REDACTED = "***redacted***"
LOCAL_KEY = "local"
SECRET_WORDS = frozenset(
    {"password", "passwd", "passphrase", "secret", "token", "credential", "credentials", "apikey", "privatekey"}
)
SECRET_PAIRS = frozenset({("api", "key"), ("private", "key"), ("access", "key"), ("client", "secret")})
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_SPLIT = re.compile(r"[_\-.\s]+")


def key_words(key: str) -> list[str]:
    return [w for w in _SPLIT.split(_CAMEL.sub("_", key).lower()) if w]


def is_secret_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    words = key_words(key)
    if any(w in SECRET_WORDS for w in words):
        return True
    return any(pair in SECRET_PAIRS for pair in zip(words, words[1:]))


def redact_settings(settings: Any) -> Any:
    """Deep copy of ``settings`` with every value under a secret key replaced by ``REDACTED``."""
    if isinstance(settings, dict):
        out: dict[str, Any] = {}
        for key, value in settings.items():
            if is_secret_key(key) and value not in (None, "", REDACTED):
                out[key] = REDACTED
            else:
                out[key] = redact_settings(value)
        return out
    if isinstance(settings, list):
        return [redact_settings(item) for item in settings]
    return copy.deepcopy(settings)


def shareable_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """What of ``settings`` may travel to another machine (artifacts, cloud sync)."""
    return redact_settings({k: v for k, v in settings.items() if k != LOCAL_KEY})


def strip_redacted(settings: Any) -> Any:
    """Deep copy of ``settings`` without the keys whose value is ``REDACTED``."""
    if isinstance(settings, dict):
        return {k: strip_redacted(v) for k, v in settings.items() if v != REDACTED}
    if isinstance(settings, list):
        return [strip_redacted(item) for item in settings]
    return copy.deepcopy(settings)


def find_secrets(settings: Any, prefix: str = "") -> list[str]:
    """Dotted paths of secret keys that still hold a real value (used by ``projkit doctor``)."""
    found: list[str] = []
    if isinstance(settings, dict):
        for key, value in settings.items():
            here = f"{prefix}.{key}" if prefix else str(key)
            if is_secret_key(key) and value not in (None, "", REDACTED):
                found.append(here)
            else:
                found.extend(find_secrets(value, here))
    elif isinstance(settings, list):
        for index, item in enumerate(settings):
            found.extend(find_secrets(item, f"{prefix}[{index}]"))
    return found
