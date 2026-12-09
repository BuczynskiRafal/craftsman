"""The line protocol: one sample per line.

    name{label="value",...} value [timestamp]

The label set is optional. The timestamp is optional; it is anything
:func:`metricsd.timeutil.parse_timestamp` accepts without spaces: milliseconds since the epoch,
seconds since the epoch (older senders) or an ISO 8601 time such as ``2024-03-01T12:00:00Z``.
A sample without one is stamped by the ingestor. Blank lines and lines starting with ``#`` are
ignored.
"""

from __future__ import annotations

import math
import re
from typing import Dict, Iterable, Iterator, Optional, Tuple

from .errors import ParseError
from .labels import format_labels, parse_labels
from .model import Sample
from .timeutil import parse_timestamp

_NAME_RE = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")


def _split_labels(line: str, pos: int) -> Tuple[str, int]:
    """Return the ``{...}`` text starting at ``pos`` and the position after it."""
    depth_quote = False
    i = pos
    while i < len(line):
        char = line[i]
        if char == "\\" and depth_quote:
            i += 2
            continue
        if char == '"':
            depth_quote = not depth_quote
        elif char == "}" and not depth_quote:
            return line[pos : i + 1], i + 1
        i += 1
    raise ParseError(f"unterminated label set: {line!r}")


def _parse_number(token: str, what: str, line: str) -> float:
    try:
        value = float(token)
    except ValueError:
        raise ParseError(f"bad {what} {token!r} in {line!r}") from None
    if not math.isfinite(value):
        raise ParseError(f"bad {what} {token!r} in {line!r}")
    return value


def _parse_timestamp(token: str, line: str) -> int:
    try:
        return parse_timestamp(token)
    except ParseError:
        raise ParseError(f"bad timestamp {token!r} in {line!r}") from None


def parse_line(line: str) -> Optional[Sample]:
    """Parse one line; None for blank lines and comments."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    match = _NAME_RE.match(line)
    if match is None:
        raise ParseError(f"line does not start with a metric name: {line!r}")
    name = match.group(0)
    pos = match.end()
    labels: Dict[str, str] = {}
    if pos < len(line) and line[pos] == "{":
        text, pos = _split_labels(line, pos)
        labels = parse_labels(text)
    fields = line[pos:].split()
    if len(fields) not in (1, 2):
        raise ParseError(f"expected 'value [timestamp]' after the series in {line!r}")
    value = _parse_number(fields[0], "value", line)
    ts = _parse_timestamp(fields[1], line) if len(fields) == 2 else None
    return Sample(name=name, value=value, ts=ts, labels=labels)


def parse_lines(lines: Iterable[str]) -> Iterator[Tuple[int, Sample]]:
    """Yield ``(line number, sample)``; a ParseError names the line number it happened on."""
    for number, line in enumerate(lines, start=1):
        try:
            sample = parse_line(line)
        except ParseError as exc:
            raise ParseError(f"line {number}: {exc}") from None
        if sample is not None:
            yield number, sample


def format_line(name: str, labels: Dict[str, str], value: float, ts: Optional[int] = None) -> str:
    text = f"{name}{format_labels(labels)} {value!r}"
    if ts is not None:
        text += f" {int(ts)}"
    return text
