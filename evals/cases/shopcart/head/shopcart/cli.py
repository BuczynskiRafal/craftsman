"""The ``shopcart`` command for staff and scripts.

    shopcart --data DIR products [--category C] --account A
    shopcart --data DIR cart open --account A [--as OTHER]
    shopcart --data DIR cart add CART SKU QTY --account A
    shopcart --data DIR cart set CART SKU QTY --account A      (QTY 0 removes the line)
    shopcart --data DIR cart show CART --account A
    shopcart --data DIR cart discount CART CODE --account A [--as OTHER]
    shopcart --data DIR cart undiscount CART CODE --account A
    shopcart --data DIR checkout CART --account A [--region R]
    shopcart --data DIR orders --account A [--as OTHER]
    shopcart --data DIR cancel ORDER --account A [--reason TEXT]
    shopcart --data DIR points --account A [--as OTHER]
    shopcart --data DIR discounts --account A
    shopcart --data DIR report sales|products|daily|funnel
    shopcart --data DIR export FILE

``--account`` is the account the command runs as (``--user`` is the old name and still
works); ``--as`` lets a staff account act for another account. ``cart coupon`` is the old name
of ``cart discount``. Output is JSON on stdout; errors go to stderr with exit code 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from shopcart import export, reports
from shopcart.api import ShopAPI
from shopcart.app import Shop
from shopcart.errors import ShopError
from shopcart.validation import optional_count, parse_quantity_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shopcart")
    parser.add_argument("--data", type=Path, required=True, help="data directory")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_account(p: argparse.ArgumentParser, acting: bool = False) -> argparse.ArgumentParser:
        p.add_argument("--account", "--user", dest="account", required=True, help="account the command runs as")
        if acting:
            p.add_argument("--as", dest="on_behalf_of", help="staff only: act for this account")
        return p

    p = with_account(sub.add_parser("products", help="list products"))
    p.add_argument("--category")

    cart = sub.add_parser("cart", help="cart commands")
    cart_sub = cart.add_subparsers(dest="cart_command", required=True)
    with_account(cart_sub.add_parser("open"), acting=True)
    for name in ("add", "set"):
        p = with_account(cart_sub.add_parser(name))
        p.add_argument("cart_id")
        p.add_argument("sku")
        p.add_argument("quantity")
    p = with_account(cart_sub.add_parser("show"))
    p.add_argument("cart_id")
    p = with_account(cart_sub.add_parser("discount", aliases=["coupon"]), acting=True)
    p.add_argument("cart_id")
    p.add_argument("code")
    p = with_account(cart_sub.add_parser("undiscount"))
    p.add_argument("cart_id")
    p.add_argument("code")

    p = with_account(sub.add_parser("checkout"))
    p.add_argument("cart_id")
    p.add_argument("--region")

    with_account(sub.add_parser("orders"), acting=True)
    p = with_account(sub.add_parser("cancel"))
    p.add_argument("order_id")
    p.add_argument("--reason", default="")
    with_account(sub.add_parser("points"), acting=True)
    with_account(sub.add_parser("discounts", help="list discount rules"))

    p = sub.add_parser("report")
    p.add_argument("kind", choices=("sales", "products", "daily", "funnel"))
    p.add_argument("--limit", help="rows of the products report (default 10)")
    p = sub.add_parser("export")
    p.add_argument("file", type=Path)
    return parser


def run(args: argparse.Namespace, shop: Shop) -> object:
    api = ShopAPI(shop)
    if args.command == "report":
        events = shop.events.all()
        if args.kind == "sales":
            return reports.sales_by_customer(events)
        if args.kind == "products":
            limit = optional_count(args.limit, "--limit")
            return reports.top_products(events) if limit is None else reports.top_products(events, limit)
        if args.kind == "funnel":
            return reports.cart_funnel(events)
        return reports.daily_revenue(events)
    if args.command == "export":
        args.file.write_text(export.orders_csv(shop.store.list_orders()), encoding="utf-8")
        return {"written": str(args.file)}

    session = api.login(args.account)
    if args.command == "products":
        return api.list_products(session, args.category)
    if args.command == "checkout":
        return api.checkout(session, args.cart_id, args.region)
    if args.command == "orders":
        return api.list_orders(session, args.on_behalf_of)
    if args.command == "cancel":
        return api.cancel_order(session, args.order_id, args.reason)
    if args.command == "points":
        return api.loyalty(session, args.on_behalf_of)
    if args.command == "discounts":
        return api.list_discounts(session)
    if args.cart_command == "open":
        return api.open_cart(session, args.on_behalf_of)
    if args.cart_command == "add":
        return api.add_item(session, args.cart_id, args.sku, parse_quantity_text(args.quantity))
    if args.cart_command == "set":
        return api.set_quantity(session, args.cart_id, args.sku, parse_quantity_text(args.quantity, allow_zero=True))
    if args.cart_command == "show":
        return api.get_cart(session, args.cart_id)
    if args.cart_command in ("discount", "coupon"):
        return api.apply_discount_code(session, args.cart_id, args.code, args.on_behalf_of)
    if args.cart_command == "undiscount":
        return api.remove_discount_code(session, args.cart_id, args.code)
    raise AssertionError(f"unhandled command {args.command}")


def main(argv: list[str] | None = None, shop: Shop | None = None) -> int:
    args = build_parser().parse_args(argv)
    shop = shop or Shop.open(args.data)
    try:
        result = run(args, shop)
    except ShopError as exc:
        print(f"error ({exc.code}): {exc}", file=sys.stderr)
        return 2
    if args.command in ("checkout", "cancel"):
        shop.save_inventory()
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
