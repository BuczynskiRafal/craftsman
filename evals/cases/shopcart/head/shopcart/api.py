"""The API the web layer and the CLI call.

Every public method takes the caller's :class:`~shopcart.auth.Session` first, checks it (see
``shopcart.auth`` for the rules), calls the services and returns plain dicts from
``shopcart.serializers``. Methods never return model objects.
"""

from __future__ import annotations

from datetime import timedelta

from shopcart import auth, loyalty, pricing, serializers, wishlist
from shopcart.app import Shop
from shopcart.auth import Session
from shopcart.cache import make_key
from shopcart.cart import Cart
from shopcart.discounts.rules import rule_from_dict
from shopcart.errors import Forbidden, NotFound, ValidationError
from shopcart.validation import require_sku


class ShopAPI:
    def __init__(self, shop: Shop) -> None:
        self.shop = shop

    # sessions

    def login(self, account_id: str, ttl_minutes: int = 60) -> Session:
        account = self.shop.accounts.get(account_id)
        return Session(
            account_id=account.account_id,
            tier=account.tier,
            is_staff=account.is_staff,
            expires_at=self.shop.clock.now() + timedelta(minutes=ttl_minutes),
        )

    def _check(self, session: Session) -> None:
        auth.require_active(session, self.shop.clock.now())

    # catalog

    def list_products(self, session: Session, category: str | None = None) -> list[dict]:
        """Active products with the prices of the session's tier and the sale price after
        the automatic discounts."""
        self._check(session)
        key = make_key("products", session.tier, category)
        now = self.shop.clock.now()

        def build() -> list[dict]:
            rows = []
            for product in self.shop.catalog.products(category):
                row = serializers.product_to_dict(product, session.tier)
                sale = self.shop.engine.sale_price(product, row["price_cents"], session.account_id, now)
                rows.append(serializers.with_sale_price(row, sale))
            return rows

        return self.shop.listing_cache.get_or_compute(key, build)

    def get_product(self, session: Session, sku: str) -> dict:
        self._check(session)
        product = self.shop.catalog.get(sku)
        if product is None:
            raise NotFound(f"no product {sku}")
        row = serializers.product_to_dict(product, session.tier)
        sale = self.shop.engine.sale_price(product, row["price_cents"], session.account_id, self.shop.clock.now())
        return serializers.with_sale_price(row, sale)

    # wishlist

    def get_wishlist(self, session: Session, on_behalf_of: str | None = None) -> list[dict]:
        self._check(session)
        account = self.shop.accounts.get(auth.acting_account(session, on_behalf_of))
        return wishlist.wishlist_view(self.shop.catalog, account.wishlist, account.tier)

    def add_to_wishlist(self, session: Session, sku: str) -> list[dict]:
        self._check(session)
        account = self.shop.accounts.get(session.account_id)
        sku = require_sku(sku)
        if sku not in account.wishlist:
            account.wishlist.append(sku)
            self.shop.accounts.update(account)
        return wishlist.wishlist_view(self.shop.catalog, account.wishlist, account.tier)

    # carts

    def _owned_cart(self, session: Session, cart_id: str) -> Cart:
        cart = self.shop.carts.get_cart(cart_id)
        auth.require_owner(session, cart.account_id)
        return cart

    def _cart_view(self, cart: Cart) -> dict:
        account = self.shop.accounts.get(cart.account_id)
        quote = pricing.quote(
            cart,
            self.shop.catalog,
            tier=account.tier,
            region=account.region,
            engine=self.shop.engine,
            now=self.shop.clock.now(),
        )
        return serializers.cart_to_dict(cart, quote)

    def open_cart(self, session: Session, on_behalf_of: str | None = None) -> dict:
        self._check(session)
        cart = self.shop.carts.open_cart_for(auth.acting_account(session, on_behalf_of))
        return self._cart_view(cart)

    def get_cart(self, session: Session, cart_id: str) -> dict:
        self._check(session)
        return self._cart_view(self._owned_cart(session, cart_id))

    def add_item(
        self, session: Session, cart_id: str, sku: str, quantity: int, expected_version: int | None = None
    ) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        cart = self.shop.carts.add_item(cart_id, sku, quantity, expected_version)
        return self._cart_view(cart)

    def set_quantity(
        self, session: Session, cart_id: str, sku: str, quantity: int, expected_version: int | None = None
    ) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        cart = self.shop.carts.set_quantity(cart_id, sku, quantity, expected_version)
        return self._cart_view(cart)

    def remove_item(self, session: Session, cart_id: str, sku: str) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        return self._cart_view(self.shop.carts.remove_item(cart_id, sku))

    def apply_discount_code(
        self, session: Session, cart_id: str, code: str, on_behalf_of: str | None = None
    ) -> dict:
        """Put a discount code on a cart. Staff applying a code for a customer pass the
        customer's account as ``on_behalf_of``; the event log records who applied it."""
        self._check(session)
        account_id = on_behalf_of or session.account_id
        cart = self.shop.carts.get_cart(cart_id)
        if cart.account_id != account_id:
            raise Forbidden(f"cart {cart_id} does not belong to {account_id}")
        cart = self.shop.carts.apply_code(cart_id, code, applied_by=session.account_id)
        return self._cart_view(cart)

    def remove_discount_code(self, session: Session, cart_id: str, code: str) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        return self._cart_view(self.shop.carts.remove_code(cart_id, code))

    # discounts

    def list_discounts(self, session: Session) -> list[dict]:
        """Staff see every rule; customers see the automatic rules they can use now."""
        self._check(session)
        now = self.shop.clock.now()
        rules = self.shop.engine.rules()
        if session.is_staff:
            return [serializers.rule_to_dict(rule) for rule in rules]
        return [
            serializers.rule_to_customer_dict(r)
            for r in rules
            if r.is_automatic and self.shop.engine.why_not(r, session.account_id, now) is None
        ]

    def add_discount_rule(self, session: Session, data: dict) -> dict:
        self._check(session)
        auth.require_staff(session)
        rule = rule_from_dict(data)
        self.shop.engine.add_rule(rule)
        self.shop.listing_cache.clear()
        return serializers.rule_to_dict(rule)

    def remove_discount_rule(self, session: Session, rule_id: str) -> dict:
        self._check(session)
        auth.require_staff(session)
        rule = self.shop.engine.remove_rule(rule_id)
        self.shop.listing_cache.clear()
        return serializers.rule_to_dict(rule)

    # orders

    def checkout(self, session: Session, cart_id: str, region: str | None = None) -> dict:
        self._check(session)
        cart = self._owned_cart(session, cart_id)
        order = self.shop.checkout.checkout(cart_id, region)
        self.shop.account_cache.scope(cart.account_id).clear()
        return serializers.order_to_dict(order)

    def list_orders(self, session: Session, on_behalf_of: str | None = None) -> list[dict]:
        """The account's orders, newest first. Cached per account; checkout and cancel clear it."""
        self._check(session)
        account_id = auth.acting_account(session, on_behalf_of)
        return self.shop.account_cache.scope(account_id).get_or_compute(
            ("orders",),
            lambda: [serializers.order_to_dict(o) for o in reversed(self.shop.orders.list_orders(account_id))],
        )

    def get_order(self, session: Session, order_id: str) -> dict:
        self._check(session)
        order = self.shop.orders.get_order(order_id)
        auth.require_owner(session, order.account_id)
        return serializers.order_to_dict(order)

    def cancel_order(self, session: Session, order_id: str, reason: str = "") -> dict:
        self._check(session)
        order = self.shop.orders.get_order(order_id)
        auth.require_owner(session, order.account_id)
        if order.status != "placed" and not session.is_staff:
            raise ValidationError("only staff can cancel an order that was paid")
        order = self.shop.orders.cancel(order_id, reason)
        self.shop.account_cache.scope(order.account_id).clear()
        return serializers.order_to_dict(order)

    def mark_paid(self, session: Session, order_id: str, reference: str) -> dict:
        self._check(session)
        auth.require_staff(session)
        order = self.shop.orders.mark_paid(order_id, reference)
        self.shop.account_cache.scope(order.account_id).clear()
        return serializers.order_to_dict(order)

    def mark_shipped(self, session: Session, order_id: str, tracking: str) -> dict:
        self._check(session)
        auth.require_staff(session)
        order = self.shop.orders.mark_shipped(order_id, tracking)
        self.shop.account_cache.scope(order.account_id).clear()
        return serializers.order_to_dict(order)

    # loyalty

    def loyalty(self, session: Session, on_behalf_of: str | None = None) -> dict:
        self._check(session)
        account_id = auth.acting_account(session, on_behalf_of)
        orders = self.shop.orders.list_orders(account_id)
        points = loyalty.balance(orders)
        return {"account_id": account_id, "points": points, "level": loyalty.level_for(points)}
