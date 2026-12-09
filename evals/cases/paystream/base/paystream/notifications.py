"""Text of the emails sent to customers. Sending is done by the mailer service."""

from __future__ import annotations

from paystream import money
from paystream.models import Customer, Invoice, Payment


def invoice_email(customer: Customer, invoice: Invoice) -> tuple[str, str]:
    cur = invoice.currency
    subject = f"Invoice {invoice.number}: {money.format_money(invoice.total, cur)} due {invoice.due_on}"
    lines = [f"Hello {customer.name},", "", f"your invoice {invoice.number} is ready.", ""]
    for line in invoice.lines:
        lines.append(f"  {line.description}: {money.format_money(line.amount, cur)}")
    if invoice.discount:
        lines.append(f"  Discount ({invoice.coupon_code}): -{money.format_money(invoice.discount, cur)}")
    lines.append(f"  Tax ({invoice.tax_rate:g}%): {money.format_money(invoice.tax, cur)}")
    lines.append(f"  Total: {money.format_money(invoice.total, cur)}")
    if invoice.paid:
        lines.append(f"  Already paid: {money.format_money(invoice.paid, cur)}")
    lines += ["", f"Amount due by {invoice.due_on}: {money.format_money(invoice.amount_due, cur)}"]
    return subject, "\n".join(lines)


def receipt_email(customer: Customer, payment: Payment, invoice: Invoice) -> tuple[str, str]:
    amount = money.format_money(payment.amount, invoice.currency)
    subject = f"Receipt for invoice {invoice.number}"
    body = f"Hello {customer.name},\n\nwe received {amount} on {payment.received_on} for invoice {invoice.number}."
    return subject, body


def dunning_email(customer: Customer, invoice: Invoice) -> tuple[str, str]:
    due = money.format_money(invoice.amount_due, invoice.currency)
    subject = f"Payment failed for invoice {invoice.number}"
    body = (
        f"Hello {customer.name},\n\nwe could not charge your card for {due}"
        f" (attempt {invoice.attempts}). Please update your payment details."
    )
    return subject, body
