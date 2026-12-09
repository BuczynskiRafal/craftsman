"""Customer e-mails, rendered from events.

The mailer process tails the event log and calls :func:`render` for every event; events without
a template are skipped. Rendering never fails because of a product that left the catalog: the
sku is shown instead of the name.
"""

from __future__ import annotations

from dataclasses import dataclass

from shopcart.accounts import AccountDirectory
from shopcart.catalog import Catalog
from shopcart.errors import NotFound
from shopcart.events import Event
from shopcart.money import format_cents


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    body: str


def _product_name(catalog: Catalog, sku: str) -> str:
    try:
        return catalog.get(sku).name
    except NotFound:
        return sku


def _order_placed(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = accounts.get(event.data["customer"])
    lines = [
        f"  {qty} x {_product_name(catalog, sku)}" for sku, qty in sorted(event.data.get("items", {}).items())
    ]
    body = "\n".join(
        [
            f"Hello {account.name},",
            "",
            f"thank you for your order {event.data['order_id']}:",
            *lines,
            "",
            f"Total: {format_cents(event.data['total_cents'])}",
        ]
    )
    return Message(account.email, f"Your order {event.data['order_id']}", body)


def _order_shipped(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = accounts.get(event.data["customer"])
    body = f"Hello {account.name},\n\nyour order {event.data['order_id']} is on its way ({event.data['tracking']})."
    return Message(account.email, f"Order {event.data['order_id']} shipped", body)


def _order_cancelled(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = accounts.get(event.data["customer"])
    reason = event.data.get("reason") or "no reason given"
    body = f"Hello {account.name},\n\nyour order {event.data['order_id']} was cancelled ({reason})."
    return Message(account.email, f"Order {event.data['order_id']} cancelled", body)


TEMPLATES = {
    "order.placed": _order_placed,
    "order.shipped": _order_shipped,
    "order.cancelled": _order_cancelled,
}


def render(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message | None:
    template = TEMPLATES.get(event.name)
    if template is None:
        return None
    return template(event, accounts, catalog)
