"""Billing library: customers, invoices, payments and a double-entry ledger."""

from .clock import Clock, FrozenClock, SystemClock, month_bounds
from .errors import (
    BillingError,
    Conflict,
    CurrencyMismatch,
    IdempotencyConflict,
    InvariantViolation,
    NotFound,
    ValidationError,
)
from .models import Customer, Invoice, InvoiceLine, InvoiceStatus, LedgerEntry, Payment, Posting
from .money import Money, allocate, percent_of, round_half_even
from .service import BillingService

__all__ = [
    "BillingError",
    "BillingService",
    "Clock",
    "Conflict",
    "CurrencyMismatch",
    "Customer",
    "FrozenClock",
    "IdempotencyConflict",
    "InvariantViolation",
    "Invoice",
    "InvoiceLine",
    "InvoiceStatus",
    "LedgerEntry",
    "Money",
    "NotFound",
    "Payment",
    "Posting",
    "SystemClock",
    "ValidationError",
    "allocate",
    "month_bounds",
    "percent_of",
    "round_half_even",
]
