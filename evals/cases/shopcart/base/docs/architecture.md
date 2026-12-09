# Architecture

```
cli.py ─┐
web ────┴─> api.py ──> services/ (carts, checkout, orders) ──> storage/ (memory, json)
              │              │
              │              └──> pricing.py ──> catalog, promotions, tax, shipping
              └──> auth.py, serializers.py, cache.py
reports.py, notifications.py, loyalty.py, wishlist.py: read-only consumers
```

## Rules

- **Money** is an `int` number of cents everywhere. Percentages are rounded half up with
  `money.percent_of`; nothing else rounds.
- **Time** comes from a `Clock`; datetimes are aware UTC; stored as `clock.iso()` strings.
- **Errors** a caller can act on are `ShopError` subclasses (`errors.py`).
- **Permissions** are checked in `api.py` only, with `auth.require_owner` for every cart or order
  id and `auth.acting_user` for every `on_behalf_of`. Services trust their callers.
- **Store** objects are copies (see `storage/base.py`); save after changing.
- **Caches**: keys are built with `cache.make_key` and contain every input of the value. Data of
  one account goes through `AccountCache.scope(account)`; every write of that account clears it.
- **Lookups**: `Catalog.get`, `Store.load_*` and `AccountDirectory.get` raise `NotFound`.

## Events

The event log is read by other processes (reports, mailer), so the payloads are a public format.
Add fields freely; renaming or removing one needs a note in the changelog.

| Event | Data |
| :--- | :--- |
| `cart.created` | `cart_id`, `user_id` |
| `cart.item_added` | `cart_id`, `user_id`, `sku`, `quantity` (new line quantity) |
| `cart.item_changed` | `cart_id`, `user_id`, `sku`, `quantity` (0: removed) |
| `cart.coupon_applied` | `cart_id`, `user_id`, `code` |
| `cart.abandoned` | `cart_id`, `user_id` |
| `order.placed` | `order_id`, `customer`, `cart_id`, `total_cents`, `items` (sku -> quantity) |
| `order.paid` | `order_id`, `customer`, `reference` |
| `order.shipped` | `order_id`, `customer`, `tracking` |
| `order.cancelled` | `order_id`, `customer`, `total_cents`, `reason` |
