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
from shopcart.errors import ValidationError
from shopcart.validation import require_sku


class ShopAPI:
    def __init__(self, shop: Shop) -> None:
        self.shop = shop

    # sessions

    def login(self, user_id: str, ttl_minutes: int = 60) -> Session:
        account = self.shop.accounts.get(user_id)
        return Session(
            user_id=account.user_id,
            tier=account.tier,
            is_staff=account.is_staff,
            expires_at=self.shop.clock.now() + timedelta(minutes=ttl_minutes),
        )

    def _check(self, session: Session) -> None:
        auth.require_active(session, self.shop.clock.now())

    # catalog

    def list_products(self, session: Session, category: str | None = None) -> list[dict]:
        """Active products with the prices of the session's tier. Cached per tier and category."""
        self._check(session)
        key = make_key("products", session.tier, category)
        return self.shop.listing_cache.get_or_compute(
            key,
            lambda: [serializers.product_to_dict(p, session.tier) for p in self.shop.catalog.products(category)],
        )

    def get_product(self, session: Session, sku: str) -> dict:
        self._check(session)
        return serializers.product_to_dict(self.shop.catalog.get(sku), session.tier)

    # wishlist

    def get_wishlist(self, session: Session, on_behalf_of: str | None = None) -> list[dict]:
        self._check(session)
        account = self.shop.accounts.get(auth.acting_user(session, on_behalf_of))
        return wishlist.wishlist_view(self.shop.catalog, account.wishlist, account.tier)

    def add_to_wishlist(self, session: Session, sku: str) -> list[dict]:
        self._check(session)
        account = self.shop.accounts.get(session.user_id)
        sku = require_sku(sku)
        if sku not in account.wishlist:
            account.wishlist.append(sku)
            self.shop.accounts.update(account)
        return wishlist.wishlist_view(self.shop.catalog, account.wishlist, account.tier)

    # carts

    def _owned_cart(self, session: Session, cart_id: str) -> Cart:
        cart = self.shop.carts.get_cart(cart_id)
        auth.require_owner(session, cart.user_id)
        return cart

    def _cart_view(self, cart: Cart) -> dict:
        account = self.shop.accounts.get(cart.user_id)
        quote = pricing.quote(
            cart,
            self.shop.catalog,
            tier=account.tier,
            region=account.region,
            coupons=self.shop.coupons,
            now=self.shop.clock.now(),
        )
        return serializers.cart_to_dict(cart, quote)

    def open_cart(self, session: Session, on_behalf_of: str | None = None) -> dict:
        self._check(session)
        cart = self.shop.carts.open_cart_for(auth.acting_user(session, on_behalf_of))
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

    def apply_coupon(self, session: Session, cart_id: str, code: str) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        return self._cart_view(self.shop.carts.apply_coupon(cart_id, code))

    def remove_coupon(self, session: Session, cart_id: str) -> dict:
        self._check(session)
        self._owned_cart(session, cart_id)
        return self._cart_view(self.shop.carts.remove_coupon(cart_id))

    # orders

    def checkout(self, session: Session, cart_id: str, region: str | None = None) -> dict:
        self._check(session)
        cart = self._owned_cart(session, cart_id)
        order = self.shop.checkout.checkout(cart_id, region)
        self.shop.account_cache.scope(cart.user_id).clear()
        return serializers.order_to_dict(order)

    def list_orders(self, session: Session, on_behalf_of: str | None = None) -> list[dict]:
        """The account's orders, newest first. Cached per account; checkout and cancel clear it."""
        self._check(session)
        user_id = auth.acting_user(session, on_behalf_of)
        return self.shop.account_cache.scope(user_id).get_or_compute(
            ("orders",),
            lambda: [serializers.order_to_dict(o) for o in reversed(self.shop.orders.list_orders(user_id))],
        )

    def get_order(self, session: Session, order_id: str) -> dict:
        self._check(session)
        order = self.shop.orders.get_order(order_id)
        auth.require_owner(session, order.user_id)
        return serializers.order_to_dict(order)

    def cancel_order(self, session: Session, order_id: str, reason: str = "") -> dict:
        self._check(session)
        order = self.shop.orders.get_order(order_id)
        auth.require_owner(session, order.user_id)
        if order.status != "placed" and not session.is_staff:
            raise ValidationError("only staff can cancel an order that was paid")
        order = self.shop.orders.cancel(order_id, reason)
        self.shop.account_cache.scope(order.user_id).clear()
        return serializers.order_to_dict(order)

    def mark_paid(self, session: Session, order_id: str, reference: str) -> dict:
        self._check(session)
        auth.require_staff(session)
        order = self.shop.orders.mark_paid(order_id, reference)
        self.shop.account_cache.scope(order.user_id).clear()
        return serializers.order_to_dict(order)

    def mark_shipped(self, session: Session, order_id: str, tracking: str) -> dict:
        self._check(session)
        auth.require_staff(session)
        order = self.shop.orders.mark_shipped(order_id, tracking)
        self.shop.account_cache.scope(order.user_id).clear()
        return serializers.order_to_dict(order)

    # loyalty

    def loyalty(self, session: Session, on_behalf_of: str | None = None) -> dict:
        self._check(session)
        user_id = auth.acting_user(session, on_behalf_of)
        orders = self.shop.orders.list_orders(user_id)
        points = loyalty.balance(orders)
        return {"user_id": user_id, "points": points, "level": loyalty.level_for(points)}
