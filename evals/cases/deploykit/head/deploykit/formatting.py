"""Human-readable rendering shared by the CLI commands."""

UNITS = ("B", "KiB", "MiB", "GiB", "TiB")


def human_size(size):
    value = float(size)
    for unit in UNITS:
        if value < 1024 or unit == UNITS[-1]:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} {UNITS[-1]}"


def human_duration(seconds):
    """'850ms', '12.4s', '3m 05s', '2h 01m' for a duration in seconds."""
    if seconds is None:
        return "-"
    seconds = float(seconds)
    if seconds < 1:
        return f"{int(round(seconds * 1000))}ms"
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes}m {secs:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"


def plural(count, word, suffix="s"):
    return f"{count} {word}{'' if count == 1 else suffix}"


def table(rows, headers=None):
    """Left-aligned columns separated by two spaces; trailing spaces are stripped."""
    rows = [[str(c) for c in row] for row in rows]
    if headers:
        rows.insert(0, [str(h) for h in headers])
    if not rows:
        return ""
    widths = [max(len(row[i]) if i < len(row) else 0 for row in rows) for i in range(max(map(len, rows)))]
    out = []
    for row in rows:
        cells = [cell.ljust(widths[i]) for i, cell in enumerate(row)]
        out.append("  ".join(cells).rstrip())
    return "\n".join(out)
