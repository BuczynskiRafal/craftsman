# Changelog

## 1.7.0

- Accounts are identified by `account_id` everywhere: models, stored records, event payloads
  (order events called it `customer`),
  API results, CSV export (`account_id` column) and the CLI (`--account`; `--user` still works).
  Records and events written by earlier releases are read as before.
- Stackable discount rules (`discounts.json`, see `docs/discounts.md`): percentage, fixed
  amount and buy-X-get-Y rules, automatic or with a code, per-account usage limits. A cart can
  carry several codes. Coupons from `coupons.json` are loaded as rules.
- Orders list their discounts (`discounts`, `discount_cents`); `order.placed` events carry
  `discount_cents`.
- Product listings show a sale price for automatic percentage discounts.
