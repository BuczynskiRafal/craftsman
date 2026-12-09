"""``{name}`` placeholders in hook command templates.

Only lower-case names made of letters and underscores are placeholders. ``{{`` and ``}}`` stand
for literal braces, so a template can still pass JSON such as
``'{{"release": "{release}"}}'``.
"""

import re

from .errors import TemplateError

PLACEHOLDER_RE = re.compile(r"\{\{|\}\}|\{([a-z_]+)\}")


def placeholders(template):
    """The placeholder names used in ``template``, in order of first use."""
    seen = []
    for match in PLACEHOLDER_RE.finditer(template):
        name = match.group(1)
        if name and name not in seen:
            seen.append(name)
    return seen


def render(template, values, quote=None):
    """Replace every placeholder of ``template`` with ``str(values[name])``.

    An unknown placeholder raises TemplateError. ``quote``, when given, is applied to every
    inserted value (hookcmds passes shlex.quote for templates that run through the shell).
    """

    def replace(match):
        text = match.group(0)
        if text == "{{":
            return "{"
        if text == "}}":
            return "}"
        name = match.group(1)
        if name not in values:
            raise TemplateError(f"unknown placeholder {{{name}}} in {template!r}")
        value = values[name]
        text = "" if value is None else str(value)
        return quote(text) if quote is not None else text

    return PLACEHOLDER_RE.sub(replace, template)
