"""Cart operations."""

from __future__ import annotations

from shopcart.cart import Cart
from shopcart.catalog import Catalog
from shopcart.clock import Clock, iso
from shopcart.errors import ConflictError, ValidationError
from shopcart.events import EventLog
from shopcart.promotions import CouponBook
from shopcart.storage.base import Store
from shopcart.validation import require_code, require_quantity, require_user_id


class CartService:
    def __init__(self, store: Store, catalog: Catalog, events: EventLog, clock: Clock, coupons: CouponBook) -> None:
        self.store = store
        self.catalog = catalog
        self.events = events
        self.clock = clock
        self.coupons = coupons

    def _now(self) -> str:
        return iso(self.clock.now())

    def create_cart(self, user_id: str) -> Cart:
        user_id = require_user_id(user_id)
        self.store.load_account(user_id)
        now = self._now()
        cart = Cart(self.store.next_id("cart"), user_id, created_at=now, updated_at=now)
        self.store.save_cart(cart)
        self.events.append("cart.created", cart_id=cart.cart_id, user_id=user_id)
        return cart

    def open_cart_for(self, user_id: str) -> Cart:
        """The account's open cart, created when it has none."""
        user_id = require_user_id(user_id)
        open_carts = self.store.list_carts(user_id=user_id, status="open")
        if open_carts:
            return open_carts[-1]
        return self.create_cart(user_id)

    def get_cart(self, cart_id: str) -> Cart:
        return self.store.load_cart(cart_id)

    def _save(self, cart: Cart, expected_version: int | None) -> None:
        if expected_version is not None:
            current = self.store.load_cart(cart.cart_id)
            if current.version != expected_version:
                raise ConflictError(f"cart {cart.cart_id} changed (version {current.version})")
        self.store.save_cart(cart)

    def add_item(self, cart_id: str, sku: str, quantity: int, expected_version: int | None = None) -> Cart:
        cart = self.store.load_cart(cart_id)
        product = self.catalog.get(sku)
        if not product.active:
            raise ValidationError(f"{product.sku} is no longer sold")
        base_version = cart.version if expected_version is None else expected_version
        line = cart.add(product.sku, quantity, self._now())
        self._save(cart, base_version)
        self.events.append(
            "cart.item_added", cart_id=cart.cart_id, user_id=cart.user_id, sku=product.sku, quantity=line.quantity
        )
        return cart

    def set_quantity(self, cart_id: str, sku: str, quantity: int, expected_version: int | None = None) -> Cart:
        cart = self.store.load_cart(cart_id)
        quantity = require_quantity(quantity, allow_zero=True)
        base_version = cart.version if expected_version is None else expected_version
        cart.set_quantity(sku, quantity, self._now())
        self._save(cart, base_version)
        self.events.append(
            "cart.item_changed", cart_id=cart.cart_id, user_id=cart.user_id, sku=sku.upper(), quantity=quantity
        )
        return cart

    def remove_item(self, cart_id: str, sku: str) -> Cart:
        return self.set_quantity(cart_id, sku, 0)

    def apply_coupon(self, cart_id: str, code: str) -> Cart:
        """Put a coupon on the cart; it replaces the previous one. Only the code is checked here,
        the minimum subtotal and expiry are checked by every quote."""
        cart = self.store.load_cart(cart_id)
        coupon = self.coupons.get(require_code(code))
        cart.set_coupon(coupon.code, self._now())
        self.store.save_cart(cart)
        self.events.append("cart.coupon_applied", cart_id=cart.cart_id, user_id=cart.user_id, code=coupon.code)
        return cart

    def remove_coupon(self, cart_id: str) -> Cart:
        cart = self.store.load_cart(cart_id)
        cart.set_coupon(None, self._now())
        self.store.save_cart(cart)
        return cart

    def abandon_stale(self, older_than: str) -> list[str]:
        """Mark open carts not changed since ``older_than`` (ISO time) as abandoned."""
        done = []
        for cart in self.store.list_carts(status="open"):
            if cart.updated_at and cart.updated_at < older_than:
                cart.status = "abandoned"
                self.store.save_cart(cart)
                self.events.append("cart.abandoned", cart_id=cart.cart_id, user_id=cart.user_id)
                done.append(cart.cart_id)
        return done
