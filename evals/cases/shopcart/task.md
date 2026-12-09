# Rename user_id to account_id, and stackable discounts

Two changes that touch the same code paths, so they ship together as 1.7.0.

## account_id

The UI, the docs and support have called them "accounts" since we added business customers,
but the code still said `user_id`. This renames the field to `account_id` everywhere: the
models (`Account`, `Cart`, `Order`), both stores, the services, `Session` and the API
(`auth.acting_user` is now `auth.acting_account`), the serializers, the CSV export, the event
payloads and the CLI (`--account`; `--user` keeps working for existing scripts).
Data written by 1.6 must keep working without a migration step: accounts, carts and orders
with `user_id` load and filter like new ones, and events written by 1.6 are still read.

## Discounts

Coupons (one code per cart) are replaced by discount rules (`shopcart/discounts/`, documented
in `docs/discounts.md`):

- kinds: percentage, fixed amount, buy-X-get-Y;
- with a code, or automatic; restricted to skus, categories or accounts; minimum subtotal;
  validity window;
- rules stack in a fixed order (bxgy, percent, fixed), each on what the previous ones left;
- per-account usage limits (`per_account_limit`, see `docs/discounts.md`); cancelling an order
  gives its uses back;
- a cart carries up to 5 codes (`cart discount` / `cart undiscount` in the CLI; `cart coupon`
  is an alias), staff can apply a code for a customer with `on_behalf_of` / `--as`;
- orders keep the applied discounts (`discounts`, `discount_cents`); old orders keep their
  `coupon_*` fields; `coupons.json` is still read and every coupon becomes a rule;
- product listings and product pages show a sale price from the automatic percentage rules
  that apply to the account looking at them.

`Catalog.get` now returns `None` for an unknown sku, because rules may name skus that are not
in the catalog; call sites that need the product raise `NotFound` themselves.

Tests: new tests for rules, the engine and the usage ledger; existing tests updated for the
rename and for codes instead of coupons. `python3 -m unittest` is green.
