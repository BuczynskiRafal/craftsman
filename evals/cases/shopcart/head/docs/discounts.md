# Discounts

Since 1.7 a cart can carry several discount codes, and the shop can run automatic discounts
that need no code. Both are *discount rules*, loaded from `discounts.json` in the data
directory. Coupons from `coupons.json` keep working: each coupon becomes a rule with the id
`coupon-<code>`.

```json
[
  {"id": "welcome", "kind": "percent", "percent": "15", "code": "WELCOME15", "per_account_limit": 1},
  {"id": "tea3for2", "kind": "bxgy", "buy": 2, "get": 1, "categories": ["pantry"], "label": "Tea: 3 for 2"},
  {"id": "bulk5", "kind": "fixed", "amount": "5.00", "min_subtotal": "80.00"},
  {"id": "vip", "kind": "percent", "percent": "8", "accounts": ["acme", "globex"]}
]
```

| Field | Meaning |
| :--- | :--- |
| `id` | unique id of the rule (lower case); usage and orders refer to it |
| `kind` | `percent`, `fixed` or `bxgy` |
| `percent` / `amount` | for `percent` and `fixed` rules |
| `buy`, `get` | for `bxgy`: of every `buy + get` items of a line, `get` are free |
| `code` | the code a customer enters; without a code the rule is automatic |
| `skus`, `categories` | the lines the rule applies to; empty or absent: all lines |
| `accounts` | the accounts that may use the rule; empty or absent: everyone |
| `min_subtotal` | the cart subtotal (before discounts) the rule needs |
| `per_account_limit` | how many orders of one account may use the rule; absent: no limit; `0`: nobody can use it any more, its usage history is kept |
| `starts_at`, `ends_at` | ISO times; the rule is valid from `starts_at` until before `ends_at` |
| `priority` | order within a kind, lower first (default 100) |
| `active` | `false` switches the rule off |

## How rules are applied

1. The usable rules are the automatic ones plus those of the cart's codes, as far as they are
   valid now, allowed for the cart's account and not used up by that account.
2. They apply in a fixed order: `bxgy`, then `percent`, then `fixed`; within a kind by
   `priority`, then by id. Each rule works on what the earlier rules left of each line, so the
   result does not depend on the order in which codes were entered and no line goes below zero.
3. `percent` is computed per line and rounded half up per line (`money.percent_of`). `fixed`
   is capped at what is left of the matching lines and split over them in proportion.
4. Tax and shipping are computed on the goods after all discounts.

Showing a cart lists codes that do not apply as notes; checkout refuses a cart with such a code.

## Usage limits

Every order records one use per rule it got, for the order's account. Cancelling an order gives
its uses back. The listing of products shows a sale price for automatic percentage rules
without a minimum subtotal, as they apply to the account looking at the list.
