"""Customer e-mails, rendered from events.

The mailer process tails the event log and calls :func:`render` for every event; events without
a template are skipped. Rendering never fails because of a product that left the catalog: the
sku is shown instead of the name. Order events written before 1.7 name the account ``customer``.
"""

from __future__ import annotations

from dataclasses import dataclass

from shopcart.accounts import Account, AccountDirectory
from shopcart.catalog import Catalog
from shopcart.events import Event
from shopcart.money import format_cents


@dataclass(frozen=True)
class Message:
    to: str
    subject: str
    body: str


def _product_name(catalog: Catalog, sku: str) -> str:
    product = catalog.get(sku)
    return product.name if product is not None else sku


def _account(event: Event, accounts: AccountDirectory) -> Account:
    data = event.data
    return accounts.get(data["account_id"] if "account_id" in data else data["customer"])


def _order_placed(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = _account(event, accounts)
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
            *([f"You saved: {format_cents(event.data['discount_cents'])}"] if event.data.get("discount_cents") else []),
            f"Total: {format_cents(event.data['total_cents'])}",
        ]
    )
    return Message(account.email, f"Your order {event.data['order_id']}", body)


def _order_shipped(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = _account(event, accounts)
    body = f"Hello {account.name},\n\nyour order {event.data['order_id']} is on its way ({event.data['tracking']})."
    return Message(account.email, f"Order {event.data['order_id']} shipped", body)


def _order_cancelled(event: Event, accounts: AccountDirectory, catalog: Catalog) -> Message:
    account = _account(event, accounts)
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
