"""Customers. Every invoice of a customer is billed in the customer's currency."""

from __future__ import annotations

from .currency import normalize_currency
from .ids import next_id
from .models import Customer
from .normalize import normalize_email, normalize_text
from .txn import mutating


class CustomersMixin:
    @mutating(subject="result.customer_id")
    def create_customer(self, name: str, email: str, *, currency: str = "USD") -> Customer:
        name = normalize_text(name, "name", max_len=120)
        email = normalize_email(email)
        currency = normalize_currency(currency)
        customer = Customer(next_id(self.store, "cus"), name, email, currency, self.clock.now())
        self.store.customers[customer.customer_id] = customer
        return customer

    def get_customer(self, customer_id: str) -> Customer:
        return self.store.get_customer(customer_id)

    def list_customers(self) -> list[Customer]:
        return sorted(self.store.customers.values(), key=lambda c: c.customer_id)
