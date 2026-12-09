"""The ``shopcart`` command for staff and scripts.

    shopcart --data DIR products [--category C] --user U
    shopcart --data DIR cart open --user U [--as OTHER]
    shopcart --data DIR cart add CART SKU QTY --user U
    shopcart --data DIR cart set CART SKU QTY --user U      (QTY 0 removes the line)
    shopcart --data DIR cart show CART --user U
    shopcart --data DIR cart coupon CART CODE --user U
    shopcart --data DIR checkout CART --user U [--region R]
    shopcart --data DIR orders --user U [--as OTHER]
    shopcart --data DIR cancel ORDER --user U [--reason TEXT]
    shopcart --data DIR points --user U [--as OTHER]
    shopcart --data DIR report sales|products|daily
    shopcart --data DIR export FILE

``--user`` is the account the command runs as; ``--as`` lets a staff account act for another
account. Output is JSON on stdout; errors go to stderr with exit code 2.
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

    def with_user(p: argparse.ArgumentParser, acting: bool = False) -> argparse.ArgumentParser:
        p.add_argument("--user", required=True, help="account the command runs as")
        if acting:
            p.add_argument("--as", dest="on_behalf_of", help="staff only: act for this account")
        return p

    p = with_user(sub.add_parser("products", help="list products"))
    p.add_argument("--category")

    cart = sub.add_parser("cart", help="cart commands")
    cart_sub = cart.add_subparsers(dest="cart_command", required=True)
    with_user(cart_sub.add_parser("open"), acting=True)
    for name in ("add", "set"):
        p = with_user(cart_sub.add_parser(name))
        p.add_argument("cart_id")
        p.add_argument("sku")
        p.add_argument("quantity")
    p = with_user(cart_sub.add_parser("show"))
    p.add_argument("cart_id")
    p = with_user(cart_sub.add_parser("coupon"))
    p.add_argument("cart_id")
    p.add_argument("code")

    p = with_user(sub.add_parser("checkout"))
    p.add_argument("cart_id")
    p.add_argument("--region")

    with_user(sub.add_parser("orders"), acting=True)
    p = with_user(sub.add_parser("cancel"))
    p.add_argument("order_id")
    p.add_argument("--reason", default="")
    with_user(sub.add_parser("points"), acting=True)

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

    session = api.login(args.user)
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
    if args.cart_command == "open":
        return api.open_cart(session, args.on_behalf_of)
    if args.cart_command == "add":
        return api.add_item(session, args.cart_id, args.sku, parse_quantity_text(args.quantity))
    if args.cart_command == "set":
        return api.set_quantity(session, args.cart_id, args.sku, parse_quantity_text(args.quantity, allow_zero=True))
    if args.cart_command == "show":
        return api.get_cart(session, args.cart_id)
    if args.cart_command == "coupon":
        return api.apply_coupon(session, args.cart_id, args.code)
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
