from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderOrder:
    id: str
    amount_minor: int
    currency: str
    status: str


@dataclass(frozen=True)
class ProviderPayment:
    id: str
    order_id: str
    amount_minor: int
    currency: str
    status: str


@dataclass(frozen=True)
class ProviderRefund:
    id: str
    payment_id: str
    amount_minor: int
    currency: str
    status: str


@dataclass(frozen=True)
class ProviderWebhookEvent:
    event_type: str
    order_id: str | None = None
    payment_id: str | None = None
    refund_id: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    status: str | None = None


class PaymentProviderError(RuntimeError):
    pass


class PaymentProvider(Protocol):
    name: str

    @property
    def checkout_key_id(self) -> str:
        ...

    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> ProviderOrder:
        ...

    async def fetch_order(self, order_id: str) -> ProviderOrder:
        ...

    async def fetch_payment(self, payment_id: str) -> ProviderPayment:
        ...

    async def create_refund(
        self,
        *,
        payment_id: str,
        amount_minor: int,
        idempotency_key: str,
        notes: dict[str, str],
    ) -> ProviderRefund:
        ...

    def verify_checkout_signature(self, *, order_id: str, payment_id: str, signature: str) -> bool:
        ...

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        ...

    def parse_webhook(self, payload: dict[str, object]) -> ProviderWebhookEvent:
        ...


class UnconfiguredPaymentProvider:
    name = "unconfigured"

    @property
    def checkout_key_id(self) -> str:
        raise PaymentProviderError("Payment provider is not configured")

    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> ProviderOrder:
        del amount_minor, currency, receipt, notes
        raise PaymentProviderError("Payment provider is not configured")

    async def fetch_order(self, order_id: str) -> ProviderOrder:
        del order_id
        raise PaymentProviderError("Payment provider is not configured")

    async def fetch_payment(self, payment_id: str) -> ProviderPayment:
        del payment_id
        raise PaymentProviderError("Payment provider is not configured")

    async def create_refund(
        self,
        *,
        payment_id: str,
        amount_minor: int,
        idempotency_key: str,
        notes: dict[str, str],
    ) -> ProviderRefund:
        del payment_id, amount_minor, idempotency_key, notes
        raise PaymentProviderError("Payment provider is not configured")

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        del order_id, payment_id, signature
        return False

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        del body, signature
        return False

    def parse_webhook(self, payload: dict[str, object]) -> ProviderWebhookEvent:
        del payload
        raise PaymentProviderError("Payment provider is not configured")
