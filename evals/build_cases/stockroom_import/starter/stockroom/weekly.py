"""Weekly activity report (mailed every Monday by cron).

A week is ``[week_start 00:00 UTC, week_start + 7 days)``. Stored timestamps
are compared with these aware bounds (see clock.py).

``changed_items`` lists the items whose ``updated_at`` falls in the week. The
buyers read it as "what actually changed", so writers only touch
``updated_at`` when they change something: a price list or a stocktake that
confirms what is already stored leaves it alone (see ``sync.apply_prices``).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from .storage import Store


@dataclass
class WeeklyReport:
    week_start: date
    totals_by_reason: dict[str, int] = field(default_factory=dict)
    movement_count: int = 0
    changed_items: list[str] = field(default_factory=list)
    busiest_sku: str | None = None


def week_bounds(week_start: date) -> tuple[datetime, datetime]:
    start = datetime.combine(week_start, time(0, 0), tzinfo=timezone.utc)
    return start, start + timedelta(days=7)


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weekly_report(store: Store, week_start: date) -> WeeklyReport:
    start, end = week_bounds(week_start)
    snap = store.read()
    report = WeeklyReport(week_start=week_start)
    totals: dict[str, int] = defaultdict(int)
    per_sku: dict[str, int] = defaultdict(int)
    for m in snap.movements:
        if start <= m.at < end:
            totals[m.reason] += m.delta
            per_sku[m.sku] += abs(m.delta)
            report.movement_count += 1
    for sku, item in sorted(snap.items.items()):
        if start <= item.updated_at < end:
            report.changed_items.append(sku)
    report.totals_by_reason = dict(totals)
    if per_sku:
        report.busiest_sku = sorted(per_sku.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return report


def format_report(report: WeeklyReport) -> list[str]:
    lines = [f"Week of {report.week_start.isoformat()}: {report.movement_count} movements"]
    for reason in sorted(report.totals_by_reason):
        lines.append(f"  {reason:<10} {report.totals_by_reason[reason]:+d}")
    lines.append(f"  changed items: {len(report.changed_items)}")
    if report.busiest_sku:
        lines.append(f"  busiest: {report.busiest_sku}")
    return lines
