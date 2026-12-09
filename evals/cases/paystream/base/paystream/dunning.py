"""Dunning: charging past-due invoices again, and giving up on them.

An open invoice is past due the day after its due date. Dunning charges it on that day, and after
each declined charge waits ``dunning_retry_days[n]`` days before the next attempt. When every
retry has been declined the invoice is written off as uncollectible and the subscription is
suspended. While retries are pending the subscription is ``past_due``. Balances below
``min_dunning_amount`` are left alone: they are carried until the customer pays.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from paystream import events, payments, posting
from paystream.config import Settings
from paystream.errors import PaymentDeclined, StateError
from paystream.gateway import GatewayClient
from paystream.models import Invoice
from paystream.store import Store


@dataclass(frozen=True)
class Action:
    invoice_id: str
    action: str  # "charged", "retry_scheduled", "written_off", "skipped"
    detail: str = ""


def is_past_due(invoice: Invoice, on: dt.date) -> bool:
    return invoice.status == "open" and invoice.due_on is not None and on > invoice.due_on


def attempt_due(invoice: Invoice, on: dt.date) -> bool:
    return is_past_due(invoice, on) and (invoice.next_attempt_on is None or invoice.next_attempt_on <= on)


def _set_subscription_status(store: Store, invoice: Invoice, status: str) -> None:
    if invoice.subscription_id is None:
        return
    sub = store.subscription(invoice.subscription_id)
    if sub.status in ("active", "past_due"):
        sub.status = status


def _write_off(store: Store, invoice: Invoice, on: dt.date) -> None:
    posting.post_write_off(store.ledger, store.ids, invoice, on)
    invoice.status = "uncollectible"
    _set_subscription_status(store, invoice, "suspended")
    events.record(store, on, "dunning.written_off", invoice=invoice.id, amount=invoice.amount_due)


def run(store: Store, gateway: GatewayClient, on: dt.date, settings: Settings) -> list[Action]:
    """One dunning pass over every open invoice; returns what was done, invoice by invoice."""
    actions = []
    for invoice in store.open_invoices():
        if not attempt_due(invoice, on):
            continue
        if invoice.amount_due < settings.min_dunning_amount:
            actions.append(Action(invoice.id, "skipped", "below the dunning minimum"))
            continue
        try:
            payment = payments.collect(store, gateway, invoice, on)
        except StateError as exc:
            actions.append(Action(invoice.id, "skipped", str(exc)))
            continue
        except PaymentDeclined as exc:
            invoice.attempts += 1
            retries = settings.dunning_retry_days
            if invoice.attempts > len(retries):
                _write_off(store, invoice, on)
                actions.append(Action(invoice.id, "written_off", str(exc)))
            else:
                invoice.next_attempt_on = on + dt.timedelta(days=retries[invoice.attempts - 1])
                _set_subscription_status(store, invoice, "past_due")
                events.record(store, on, "dunning.retry", invoice=invoice.id, attempt=invoice.attempts)
                actions.append(Action(invoice.id, "retry_scheduled", str(invoice.next_attempt_on)))
            continue
        _set_subscription_status(store, invoice, "active")
        actions.append(Action(invoice.id, "charged", payment.id))
    return actions
