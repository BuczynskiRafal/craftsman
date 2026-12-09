# Refunds for paid invoices

Support currently refunds customers by hand-editing the books. Add partial and full refunds
to the billing library so the payment gateway can call them.

New `BillingService` method:

- `refund(invoice_id, amount_cents=None, *, reason, idempotency_key, currency=None) -> Refund`
  Gives back money the customer paid on an invoice. `amount_cents` is a positive integer
  number of cents; `None` refunds everything paid on the invoice that has not been refunded
  yet. `currency`, when given, must be the invoice's currency. `reason` is required text.
  Refunding more than was paid and not yet refunded, refunding an invoice nothing was paid
  on, or a non-positive amount raises `ValidationError`; an unknown invoice raises `NotFound`.
  `idempotency_key` works like the one on `record_payment`: the gateway client retries
  refund calls with the same key.
- `list_refunds(invoice_id) -> list[Refund]`, oldest first.
- `Refund` (export it from `billing`) has at least `refund_id`, `invoice_id`,
  `amount_cents`, `currency`, `reason` and `created_at`.

A refund gives back both the price and the tax charged on it, so it must show up in the
monthly revenue report (`billing.reports.revenue_report`) of the month it happened in as
lower revenue for the invoiced products, lower tax, and cash paid out.

Follow the project's existing conventions and add tests for the feature.
