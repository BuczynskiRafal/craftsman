"""Plain-text tables for the CLI."""

from __future__ import annotations

from typing import List, Sequence


def table(headers: Sequence[str], rows: Sequence[Sequence[object]], numeric: Sequence[int] = ()) -> str:
    """Columns separated by two spaces; columns whose index is in ``numeric`` are right-aligned."""
    cells: List[List[str]] = [[str(h) for h in headers]] + [[str(c) for c in row] for row in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    lines = []
    for row in cells:
        parts = []
        for i, cell in enumerate(row):
            parts.append(cell.rjust(widths[i]) if i in numeric else cell.ljust(widths[i]))
        lines.append("  ".join(parts).rstrip())
    return "\n".join(lines)


def format_value(value: float) -> str:
    """Values as the CLI shows them: up to 6 significant digits."""
    return f"{value:.6g}"
