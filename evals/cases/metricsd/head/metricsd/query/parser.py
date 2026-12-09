"""Parser of the query language.

    query     := selector | call
    call      := FUNCTION "(" [NUMBER ","] selector ")"
    selector  := NAME [ "{" matchers "}" ] [ "[" DURATION "]" ]

Examples: ``cpu``, ``cpu{host="a"}``, ``avg(cpu{dc=~"eu.*"}[5m])``, ``quantile(0.9, latency[1h])``.
A range (``[5m]``) is a duration as :func:`metricsd.timeutil.parse_duration` reads it; the parsed
selector holds it in milliseconds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple, Union

from ..errors import ParseError
from ..labels import Matcher, parse_matchers
from ..timeutil import parse_duration

_NAME_RE = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")
_NUMBER_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


@dataclass(frozen=True)
class Selector:
    name: str
    matchers: Tuple[Matcher, ...] = ()
    range_ms: Optional[int] = None


@dataclass(frozen=True)
class Call:
    fn: str
    args: Tuple[float, ...]
    selector: Selector


Expr = Union[Selector, Call]


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    def skip(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def peek(self) -> str:
        self.skip()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def expect(self, char: str) -> None:
        if self.peek() != char:
            found = self.peek() or "end of query"
            raise ParseError(f"expected {char!r} at position {self.pos}, found {found!r} in {self.text!r}")
        self.pos += 1

    def regex(self, pattern: "re.Pattern[str]", what: str) -> str:
        self.skip()
        match = pattern.match(self.text, self.pos)
        if match is None:
            raise ParseError(f"expected {what} at position {self.pos} in {self.text!r}")
        self.pos = match.end()
        return match.group(0)

    def until(self, char: str) -> str:
        """Text up to (not including) the next ``char`` outside double quotes; consumes ``char``."""
        start = self.pos
        quoted = False
        while self.pos < len(self.text):
            current = self.text[self.pos]
            if current == "\\" and quoted:
                self.pos += 2
                continue
            if current == '"':
                quoted = not quoted
            elif current == char and not quoted:
                found = self.text[start : self.pos]
                self.pos += 1
                return found
            self.pos += 1
        raise ParseError(f"missing {char!r} in {self.text!r}")

    def at_end(self) -> bool:
        self.skip()
        return self.pos >= len(self.text)


def _selector(reader: _Reader, name: str) -> Selector:
    matchers: Tuple[Matcher, ...] = ()
    if reader.peek() == "{":
        reader.expect("{")
        matchers = tuple(parse_matchers("{" + reader.until("}") + "}"))
    window_ms: Optional[int] = None
    if reader.peek() == "[":
        reader.expect("[")
        window_ms = parse_duration(reader.until("]"))
        if window_ms <= 0:
            raise ParseError(f"a range must be positive in {reader.text!r}")
    return Selector(name, matchers, window_ms)


def parse_query(text: str) -> Expr:
    reader = _Reader(text)
    name = reader.regex(_NAME_RE, "a metric or function name")
    if reader.peek() != "(":
        expr: Expr = _selector(reader, name)
    else:
        reader.expect("(")
        args = []
        reader.skip()
        if _NUMBER_RE.match(reader.text, reader.pos):
            args.append(float(reader.regex(_NUMBER_RE, "a number")))
            reader.expect(",")
        inner = reader.regex(_NAME_RE, "a metric name")
        expr = Call(name, tuple(args), _selector(reader, inner))
        reader.expect(")")
    if not reader.at_end():
        raise ParseError(f"unexpected text at position {reader.pos} in {text!r}")
    return expr
