"""Label sets and label matchers.

A label set is a ``dict`` of ``str`` to ``str``. Its canonical form, used inside series keys, is a
tuple of ``(name, value)`` pairs sorted by name. The text form is ``{host="a",dc="eu"}``; values
are double-quoted and backslash, double quote and newline are escaped.

A matcher selects series by one label: ``host="a"`` (equal), ``host!="a"`` (not equal),
``host=~"web.*"`` (regular expression, anchored) and ``host!~"web.*"``. A label that is absent
counts as the empty string, as in Prometheus.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Mapping, NamedTuple, Tuple

from .errors import ParseError

LABEL_NAME_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")
MATCH_OPS = ("=~", "!~", "!=", "=")

CanonicalLabels = Tuple[Tuple[str, str], ...]


def canonical(labels: Mapping[str, str]) -> CanonicalLabels:
    """The sorted tuple form of a label set."""
    return tuple(sorted((str(k), str(v)) for k, v in labels.items()))


def escape_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def format_labels(labels: Mapping[str, str] | CanonicalLabels) -> str:
    """``{a="1",b="2"}``, or the empty string for no labels."""
    pairs = canonical(dict(labels)) if not isinstance(labels, tuple) else labels
    if not pairs:
        return ""
    return "{" + ",".join(f'{k}="{escape_value(v)}"' for k, v in pairs) + "}"


def _read_quoted(text: str, pos: int) -> Tuple[str, int]:
    """Read a double-quoted value starting at ``text[pos] == '"'``; return (value, next position)."""
    if pos >= len(text) or text[pos] != '"':
        raise ParseError(f"expected '\"' at position {pos} in {text!r}")
    out: List[str] = []
    pos += 1
    while pos < len(text):
        char = text[pos]
        if char == "\\":
            if pos + 1 >= len(text):
                break
            nxt = text[pos + 1]
            out.append({"n": "\n", "\\": "\\", '"': '"'}.get(nxt, "\\" + nxt))
            pos += 2
            continue
        if char == '"':
            return "".join(out), pos + 1
        out.append(char)
        pos += 1
    raise ParseError(f"unterminated string in {text!r}")


def _skip_spaces(text: str, pos: int) -> int:
    while pos < len(text) and text[pos] in " \t":
        pos += 1
    return pos


def _scan(text: str, allow_ops: bool) -> List[Tuple[str, str, str]]:
    """Scan ``{name op "value", ...}`` into (name, op, value) triples."""
    text = text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        raise ParseError(f"label set must be enclosed in braces: {text!r}")
    found: List[Tuple[str, str, str]] = []
    pos = _skip_spaces(text, 1)
    end = len(text) - 1
    while pos < end:
        match = LABEL_NAME_RE.match(text, pos)
        if match is None:
            raise ParseError(f"bad label name at position {pos} in {text!r}")
        name = match.group(0)
        pos = _skip_spaces(text, match.end())
        for op in MATCH_OPS:
            if text.startswith(op, pos):
                break
        else:
            raise ParseError(f"expected an operator after {name!r} in {text!r}")
        if op != "=" and not allow_ops:
            raise ParseError(f"operator {op!r} is not allowed in a label set: {text!r}")
        pos = _skip_spaces(text, pos + len(op))
        value, pos = _read_quoted(text, pos)
        found.append((name, op, value))
        pos = _skip_spaces(text, pos)
        if pos < end:
            if text[pos] != ",":
                raise ParseError(f"expected ',' at position {pos} in {text!r}")
            pos = _skip_spaces(text, pos + 1)
    return found


def parse_labels(text: str) -> Dict[str, str]:
    """Parse ``{a="1",b="2"}`` (or the empty string) into a dict."""
    if not text.strip():
        return {}
    labels: Dict[str, str] = {}
    for name, _, value in _scan(text, allow_ops=False):
        if name in labels:
            raise ParseError(f"duplicate label {name!r} in {text!r}")
        labels[name] = value
    return labels


class Matcher(NamedTuple):
    name: str
    op: str
    value: str

    def matches(self, labels: Mapping[str, str]) -> bool:
        actual = labels.get(self.name, "")
        if self.op == "=":
            return actual == self.value
        if self.op == "!=":
            return actual != self.value
        found = re.fullmatch(self.value, actual) is not None
        return found if self.op == "=~" else not found

    def __str__(self) -> str:
        return f'{self.name}{self.op}"{escape_value(self.value)}"'


def parse_matchers(text: str) -> List[Matcher]:
    """Parse ``{host=~"web.*",dc!="us"}`` into matchers; regular expressions are checked."""
    if not text.strip():
        return []
    matchers = []
    for name, op, value in _scan(text, allow_ops=True):
        if op in ("=~", "!~"):
            try:
                re.compile(value)
            except re.error as exc:
                raise ParseError(f"bad regular expression {value!r}: {exc}") from None
        matchers.append(Matcher(name, op, value))
    return matchers


def matches_all(matchers: Iterable[Matcher], labels: Mapping[str, str]) -> bool:
    return all(m.matches(labels) for m in matchers)
