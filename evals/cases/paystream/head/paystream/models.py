"""Records kept in the store. Amounts are integer cents (see money.py); dates are ``datetime.date``."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from paystream import money

SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due", "suspended", "cancelled")
INVOICE_STATUSES = ("draft", "open", "paid", "void", "uncollectible")
CREDIT_NOTE_STATUSES = ("issued", "void")
LINE_KINDS = ("plan", "addon", "setup", "proration", "adjustment")
PAYMENT_METHODS = ("card", "bank", "balance")


def _date(value: str | None) -> dt.date | None:
    return dt.date.fromisoformat(value) if value else None


def _iso(value: dt.date | None) -> str | None:
    return value.isoformat() if value else None


@dataclass
class Customer:
    id: str
    name: str
    email: str
    region: str
    currency: str = "USD"
    balance: int = 0  # account credit (cents) the customer can spend on future invoices
    gateway_ref: str = ""
    created_on: dt.date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "region": self.region,
            "currency": self.currency,
            "credit": self.balance,
            "gateway_ref": self.gateway_ref,
            "created_on": _iso(self.created_on),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Customer":
        return cls(
            id=data["id"],
            name=data["name"],
            email=data["email"],
            region=data["region"],
            currency=data.get("currency", "USD"),
            balance=int(data.get("credit", 0)),
            gateway_ref=data.get("gateway_ref", ""),
            created_on=_date(data.get("created_on")),
        )


@dataclass
class Plan:
    code: str
    name: str
    price: int
    interval: str = "month"
    kind: str = "base"  # "base" plans are subscribed to, "addon" plans ride on a base plan
    trial_days: int = 0
    setup_fee: int = 0
    active: bool = True


@dataclass
class Subscription:
    id: str
    customer_id: str
    plan_code: str
    status: str
    period_start: dt.date
    period_end: dt.date
    quantity: int = 1
    addons: dict[str, int] = field(default_factory=dict)
    coupon_code: str | None = None
    coupon_uses: int = 0
    cancel_at_period_end: bool = False
    anchor_day: int | None = None
    created_on: dt.date | None = None
    cancelled_on: dt.date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "plan_code": self.plan_code,
            "status": self.status,
            "period_start": _iso(self.period_start),
            "period_end": _iso(self.period_end),
            "quantity": self.quantity,
            "addons": dict(self.addons),
            "coupon_code": self.coupon_code,
            "coupon_uses": self.coupon_uses,
            "cancel_at_period_end": self.cancel_at_period_end,
            "anchor_day": self.anchor_day,
            "created_on": _iso(self.created_on),
            "cancelled_on": _iso(self.cancelled_on),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Subscription":
        return cls(
            id=data["id"],
            customer_id=data["customer_id"],
            plan_code=data["plan_code"],
            status=data["status"],
            period_start=dt.date.fromisoformat(data["period_start"]),
            period_end=dt.date.fromisoformat(data["period_end"]),
            quantity=data.get("quantity", 1),
            addons=dict(data.get("addons", {})),
            coupon_code=data.get("coupon_code"),
            coupon_uses=data.get("coupon_uses", 0),
            cancel_at_period_end=data.get("cancel_at_period_end", False),
            anchor_day=data.get("anchor_day"),
            created_on=_date(data.get("created_on")),
            cancelled_on=_date(data.get("cancelled_on")),
        )


@dataclass
class InvoiceLine:
    description: str
    amount: int
    kind: str = "plan"
    plan_code: str = ""
    quantity: int = 1
    unit_price: int = 0
    taxable: bool = True
    period_start: dt.date | None = None
    period_end: dt.date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "amount": self.amount,
            "kind": self.kind,
            "plan_code": self.plan_code,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "taxable": self.taxable,
            "period_start": _iso(self.period_start),
            "period_end": _iso(self.period_end),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InvoiceLine":
        return cls(
            description=data["description"],
            amount=data["amount"],
            kind=data.get("kind", "plan"),
            plan_code=data.get("plan_code", ""),
            quantity=data.get("quantity", 1),
            unit_price=data.get("unit_price", 0),
            taxable=data.get("taxable", True),
            period_start=_date(data.get("period_start")),
            period_end=_date(data.get("period_end")),
        )


@dataclass
class Invoice:
    id: str
    customer_id: str
    subscription_id: str | None
    status: str = "draft"
    number: str = ""
    currency: str = "USD"
    lines: list[InvoiceLine] = field(default_factory=list)
    subtotal: int = 0
    discount: int = 0
    tax: int = 0
    total: int = 0
    paid: int = 0
    credited: int = 0  # credit notes applied against this invoice
    tax_region: str = ""
    tax_rate: float = 0.0
    coupon_code: str | None = None
    issued_on: dt.date | None = None
    due_on: dt.date | None = None
    attempts: int = 0
    next_attempt_on: dt.date | None = None

    @property
    def amount_due(self) -> int:
        return self.total - self.paid - self.credited

    def line_nets(self) -> list[int]:
        """Each line's amount after its share of the discount.

        The discount is split over the lines in proportion to their positive amounts with
        ``money.allocate``, so the shares add up to the discount exactly.
        """
        if not self.discount:
            return [line.amount for line in self.lines]
        shares = money.allocate(self.discount, [max(line.amount, 0) for line in self.lines])
        return [line.amount - share for line, share in zip(self.lines, shares)]

    def line_taxes(self) -> list[int]:
        """The invoice's tax split over its lines, in proportion to their taxable net amounts.

        Lines that are not taxable get 0. posting.py books the tax line by line with these
        shares, and credit notes give back (part of) a line's share.
        """
        nets = [net if line.taxable else 0 for line, net in zip(self.lines, self.line_nets())]
        taxable = sum(nets)
        if not self.tax or not taxable:
            return [0] * len(self.lines)
        return [money.prorate(self.tax, net, taxable) for net in nets]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "subscription_id": self.subscription_id,
            "status": self.status,
            "number": self.number,
            "currency": self.currency,
            "lines": [line.to_dict() for line in self.lines],
            "subtotal": self.subtotal,
            "discount": self.discount,
            "tax": self.tax,
            "total": self.total,
            "paid": self.paid,
            "credited": self.credited,
            "tax_region": self.tax_region,
            "tax_rate": self.tax_rate,
            "coupon_code": self.coupon_code,
            "issued_on": _iso(self.issued_on),
            "due_on": _iso(self.due_on),
            "attempts": self.attempts,
            "next_attempt_on": _iso(self.next_attempt_on),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Invoice":
        return cls(
            id=data["id"],
            customer_id=data["customer_id"],
            subscription_id=data.get("subscription_id"),
            status=data.get("status", "draft"),
            number=data.get("number", ""),
            currency=data.get("currency", "USD"),
            lines=[InvoiceLine.from_dict(line) for line in data.get("lines", [])],
            subtotal=data.get("subtotal", 0),
            discount=data.get("discount", 0),
            tax=data.get("tax", 0),
            total=data.get("total", 0),
            paid=data.get("paid", 0),
            credited=data.get("credited", 0),
            tax_region=data.get("tax_region", ""),
            tax_rate=data.get("tax_rate", 0.0),
            coupon_code=data.get("coupon_code"),
            issued_on=_date(data.get("issued_on")),
            due_on=_date(data.get("due_on")),
            attempts=data.get("attempts", 0),
            next_attempt_on=_date(data.get("next_attempt_on")),
        )


@dataclass
class Payment:
    id: str
    invoice_id: str
    customer_id: str
    amount: int
    received_on: dt.date
    method: str = "card"
    reference: str = ""
    refunded: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "invoice_id": self.invoice_id,
            "customer_id": self.customer_id,
            "amount": self.amount,
            "received_on": self.received_on.isoformat(),
            "method": self.method,
            "reference": self.reference,
            "refunded": self.refunded,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Payment":
        return cls(
            id=data["id"],
            invoice_id=data["invoice_id"],
            customer_id=data["customer_id"],
            amount=data["amount"],
            received_on=dt.date.fromisoformat(data["received_on"]),
            method=data.get("method", "card"),
            reference=data.get("reference", ""),
            refunded=data.get("refunded", 0),
        )


@dataclass
class Refund:
    id: str
    payment_id: str
    amount: int
    created_on: dt.date
    reason: str = ""
    gateway_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "payment_id": self.payment_id,
            "amount": self.amount,
            "created_on": self.created_on.isoformat(),
            "reason": self.reason,
            "gateway_ref": self.gateway_ref,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Refund":
        return cls(
            id=data["id"],
            payment_id=data["payment_id"],
            amount=data["amount"],
            created_on=dt.date.fromisoformat(data["created_on"]),
            reason=data.get("reason", ""),
            gateway_ref=data.get("gateway_ref", ""),
        )


@dataclass
class CreditNoteLine:
    description: str
    amount: int  # net amount credited, before tax
    tax: int
    revenue_account: str
    line_index: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "amount": self.amount,
            "tax": self.tax,
            "revenue_account": self.revenue_account,
            "line_index": self.line_index,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CreditNoteLine":
        return cls(data["description"], data["amount"], data["tax"], data["revenue_account"], data["line_index"])


@dataclass
class CreditNote:
    id: str
    number: str
    invoice_id: str
    customer_id: str
    issued_on: dt.date
    reason: str
    lines: list[CreditNoteLine] = field(default_factory=list)
    status: str = "issued"
    applied: int = 0  # taken off the invoice's amount due
    to_balance: int = 0  # added to the customer's account credit

    @property
    def subtotal(self) -> int:
        return sum(line.amount for line in self.lines)

    @property
    def tax(self) -> int:
        return sum(line.tax for line in self.lines)

    @property
    def total(self) -> int:
        return self.subtotal + self.tax

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "invoice_id": self.invoice_id,
            "customer_id": self.customer_id,
            "issued_on": self.issued_on.isoformat(),
            "reason": self.reason,
            "lines": [line.to_dict() for line in self.lines],
            "status": self.status,
            "applied": self.applied,
            "to_balance": self.to_balance,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CreditNote":
        return cls(
            id=data["id"],
            number=data["number"],
            invoice_id=data["invoice_id"],
            customer_id=data["customer_id"],
            issued_on=dt.date.fromisoformat(data["issued_on"]),
            reason=data.get("reason", ""),
            lines=[CreditNoteLine.from_dict(line) for line in data.get("lines", [])],
            status=data.get("status", "issued"),
            applied=data.get("applied", 0),
            to_balance=data.get("to_balance", 0),
        )
