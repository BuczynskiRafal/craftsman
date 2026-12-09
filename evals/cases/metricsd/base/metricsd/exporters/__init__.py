"""Exporters: write the store (or rollups) in an interchange format, and read it back.

``jsonl``  one JSON object per point (see jsonl.py)
``prom``   Prometheus-style text exposition (see promtext.py)
"""

from __future__ import annotations

from types import ModuleType
from typing import Dict

from ..errors import ValidationError
from . import jsonl, promtext

EXPORTERS: Dict[str, ModuleType] = {"jsonl": jsonl, "prom": promtext}


def get_exporter(name: str) -> ModuleType:
    try:
        return EXPORTERS[name]
    except KeyError:
        raise ValidationError(f"unknown export format {name!r} (known: {', '.join(sorted(EXPORTERS))})") from None
