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


def render(template, values):
    """Replace every placeholder of ``template`` with ``str(values[name])``.

    An unknown placeholder raises TemplateError; values are inserted verbatim.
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
        return "" if value is None else str(value)

    return PLACEHOLDER_RE.sub(replace, template)
