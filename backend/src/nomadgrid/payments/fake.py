from __future__ import annotations

import hashlib
import hmac
from uuid import uuid4

from nomadgrid.payments.provider import (
    PaymentProviderError,
    ProviderOrder,
    ProviderPayment,
    ProviderRefund,
    ProviderWebhookEvent,
)


class FakePaymentProvider:
    name = "fake"

    def __init__(self, secret: str = "local-fake-payment-secret") -> None:
        self._secret = secret
        self._orders: dict[str, ProviderOrder] = {}
        self._payments: dict[str, ProviderPayment] = {}
        self._refunds_by_key: dict[str, ProviderRefund] = {}

    @property
    def checkout_key_id(self) -> str:
        return "fake_test_key"

    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> ProviderOrder:
        del receipt, notes
        order = ProviderOrder(
            id=f"fake_order_{uuid4().hex}",
            amount_minor=amount_minor,
            currency=currency,
            status="created",
        )
        self._orders[order.id] = order
        return order

    async def fetch_order(self, order_id: str) -> ProviderOrder:
        try:
            return self._orders[order_id]
        except KeyError as exc:
            raise PaymentProviderError("Fake payment order not found") from exc

    async def fetch_payment(self, payment_id: str) -> ProviderPayment:
        try:
            return self._payments[payment_id]
        except KeyError as exc:
            raise PaymentProviderError("Fake payment not found") from exc

    async def create_refund(
        self,
        *,
        payment_id: str,
        amount_minor: int,
        idempotency_key: str,
        notes: dict[str, str],
    ) -> ProviderRefund:
        del notes
        if idempotency_key in self._refunds_by_key:
            return self._refunds_by_key[idempotency_key]
        payment = await self.fetch_payment(payment_id)
        refund = ProviderRefund(
            id=f"fake_refund_{uuid4().hex}",
            payment_id=payment_id,
            amount_minor=amount_minor,
            currency=payment.currency,
            status="processed",
        )
        self._refunds_by_key[idempotency_key] = refund
        return refund

    def verify_checkout_signature(self, *, order_id: str, payment_id: str, signature: str) -> bool:
        return hmac.compare_digest(
            self.sign_checkout(order_id=order_id, payment_id=payment_id), signature
        )

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        return hmac.compare_digest(self.sign_webhook(body), signature)

    def parse_webhook(self, payload: dict[str, object]) -> ProviderWebhookEvent:
        return parse_razorpay_webhook_shape(payload)

    def capture_order(self, order_id: str) -> ProviderPayment:
        order = self._orders[order_id]
        payment = ProviderPayment(
            id=f"fake_payment_{uuid4().hex}",
            order_id=order.id,
            amount_minor=order.amount_minor,
            currency=order.currency,
            status="captured",
        )
        self._payments[payment.id] = payment
        self._orders[order_id] = ProviderOrder(
            id=order.id,
            amount_minor=order.amount_minor,
            currency=order.currency,
            status="paid",
        )
        return payment

    def sign_checkout(self, *, order_id: str, payment_id: str) -> str:
        message = f"{order_id}|{payment_id}".encode()
        return hmac.new(self._secret.encode(), message, hashlib.sha256).hexdigest()

    def sign_webhook(self, body: bytes) -> str:
        return hmac.new(self._secret.encode(), body, hashlib.sha256).hexdigest()


def parse_razorpay_webhook_shape(payload: dict[str, object]) -> ProviderWebhookEvent:
    event_type = str(payload.get("event", ""))
    if event_type.startswith("payment."):
        entity = _entity(payload, "payment")
        if entity is None:
            raise PaymentProviderError("Payment webhook payload is missing payment.entity")
        return ProviderWebhookEvent(
            event_type=event_type,
            order_id=_optional_str(entity.get("order_id")),
            payment_id=_optional_str(entity.get("id")),
            amount_minor=_optional_int(entity.get("amount")),
            currency=_optional_str(entity.get("currency")),
            status=_optional_str(entity.get("status")),
        )
    if event_type.startswith("refund."):
        entity = _entity(payload, "refund")
        if entity is None:
            raise PaymentProviderError("Refund webhook payload is missing refund.entity")
        return ProviderWebhookEvent(
            event_type=event_type,
            payment_id=_optional_str(entity.get("payment_id")),
            refund_id=_optional_str(entity.get("id")),
            amount_minor=_optional_int(entity.get("amount")),
            currency=_optional_str(entity.get("currency")),
            status=_optional_str(entity.get("status")),
        )
    return ProviderWebhookEvent(event_type=event_type)


def _entity(payload: dict[str, object], name: str) -> dict[str, object] | None:
    outer = payload.get("payload")
    if not isinstance(outer, dict):
        return None
    container = outer.get(name)
    if not isinstance(container, dict):
        return None
    entity = container.get("entity")
    return entity if isinstance(entity, dict) else None


def _optional_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None
