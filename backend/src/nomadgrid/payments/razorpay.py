from __future__ import annotations

import hashlib
import hmac
from typing import Any

import httpx

from nomadgrid.payments.fake import parse_razorpay_webhook_shape
from nomadgrid.payments.provider import (
    PaymentProviderError,
    ProviderOrder,
    ProviderPayment,
    ProviderRefund,
    ProviderWebhookEvent,
)


class RazorpayPaymentProvider:
    name = "razorpay"

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        base_url: str = "https://api.razorpay.com/v1",
        timeout_seconds: float = 10.0,
    ) -> None:
        self._key_id = key_id
        self._key_secret = key_secret
        self._webhook_secret = webhook_secret
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    @property
    def checkout_key_id(self) -> str:
        return self._key_id

    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> ProviderOrder:
        data = await self._request(
            "POST",
            "/orders",
            json={
                "amount": amount_minor,
                "currency": currency,
                "receipt": receipt,
                "notes": notes,
            },
        )
        return ProviderOrder(
            id=_required_str(data, "id"),
            amount_minor=_required_int(data, "amount"),
            currency=_required_str(data, "currency"),
            status=_required_str(data, "status"),
        )

    async def fetch_order(self, order_id: str) -> ProviderOrder:
        data = await self._request("GET", f"/orders/{order_id}")
        return ProviderOrder(
            id=_required_str(data, "id"),
            amount_minor=_required_int(data, "amount"),
            currency=_required_str(data, "currency"),
            status=_required_str(data, "status"),
        )

    async def fetch_payment(self, payment_id: str) -> ProviderPayment:
        data = await self._request("GET", f"/payments/{payment_id}")
        return ProviderPayment(
            id=_required_str(data, "id"),
            order_id=_required_str(data, "order_id"),
            amount_minor=_required_int(data, "amount"),
            currency=_required_str(data, "currency"),
            status=_required_str(data, "status"),
        )

    async def create_refund(
        self,
        *,
        payment_id: str,
        amount_minor: int,
        idempotency_key: str,
        notes: dict[str, str],
    ) -> ProviderRefund:
        data = await self._request(
            "POST",
            f"/payments/{payment_id}/refund",
            headers={"X-Refund-Idempotency": idempotency_key},
            json={"amount": amount_minor, "notes": notes},
        )
        return ProviderRefund(
            id=_required_str(data, "id"),
            payment_id=_required_str(data, "payment_id"),
            amount_minor=_required_int(data, "amount"),
            currency=_required_str(data, "currency"),
            status=_required_str(data, "status"),
        )

    def verify_checkout_signature(self, *, order_id: str, payment_id: str, signature: str) -> bool:
        message = f"{order_id}|{payment_id}".encode()
        expected = hmac.new(self._key_secret.encode(), message, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)

    def verify_webhook_signature(self, *, body: bytes, signature: str) -> bool:
        expected = hmac.new(self._webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)

    def parse_webhook(self, payload: dict[str, object]) -> ProviderWebhookEvent:
        return parse_razorpay_webhook_shape(payload)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, object] | None = None,
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                auth=(self._key_id, self._key_secret),
                timeout=self._timeout,
            ) as client:
                response = await client.request(method, path, headers=headers, json=json)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise PaymentProviderError(
                f"Razorpay rejected the request with HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise PaymentProviderError("Razorpay request failed") from exc
        payload = response.json()
        if not isinstance(payload, dict):
            raise PaymentProviderError("Razorpay returned a non-object response")
        return payload


def _required_str(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise PaymentProviderError(f"Razorpay response missing {key}")
    return value


def _required_int(payload: dict[str, Any], key: str) -> int:
    value = payload.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise PaymentProviderError(f"Razorpay response missing {key}")
    return value
