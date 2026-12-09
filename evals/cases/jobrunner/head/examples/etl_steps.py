"""Job functions of the example ETL pipeline (examples/etl.json).

The data is generated, so the example runs anywhere:

    python3 -m jobrunner -f examples/etl.json run
"""

from __future__ import annotations

from typing import Any

REGIONS = ("north", "south", "east", "west")


def extract(ctx: Any) -> list[dict[str, Any]]:
    """Rows of a fake table: ``rows`` rows with an id and a region."""
    table = ctx.param("table")
    rows = int(ctx.param("rows", 10))
    ctx.log.info("extracting %d rows from %s", rows, table)
    if table == "customers":
        return [{"customer": i, "region": REGIONS[i % len(REGIONS)]} for i in range(rows)]
    return [{"order": i, "customer": i % 40, "amount": 10 + (i * 7) % 90} for i in range(rows)]


def join(ctx: Any) -> list[dict[str, Any]]:
    customers = {row["customer"]: row for row in ctx.output_of("extract-customers")}
    joined = []
    for order in ctx.output_of("extract-orders"):
        customer = customers.get(order["customer"])
        if customer is not None:
            joined.append({**order, "region": customer["region"]})
    return joined


def aggregate(ctx: Any) -> dict[str, int]:
    key = ctx.param("by", "region")
    totals: dict[str, int] = {}
    for row in ctx.output_of("join"):
        totals[row[key]] = totals.get(row[key], 0) + int(row["amount"])
    return dict(sorted(totals.items()))


def publish(ctx: Any) -> dict[str, Any]:
    totals = ctx.output_of("aggregate")
    return {"regions": len(totals), "total": sum(totals.values()), "by_region": totals}
