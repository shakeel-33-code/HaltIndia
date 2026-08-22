from __future__ import annotations

import hashlib
import hmac
import json

from nomadgrid.payments.fake import FakePaymentProvider
from nomadgrid.payments.razorpay import RazorpayPaymentProvider


def test_razorpay_checkout_signature_uses_server_order_id() -> None:
    provider = RazorpayPaymentProvider(
        key_id="rzp_test_key",
        key_secret="secret-value",
        webhook_secret="webhook-value",
    )
    expected = hmac.new(
        b"secret-value", b"order_123|pay_456", hashlib.sha256
    ).hexdigest()
    assert provider.verify_checkout_signature(
        order_id="order_123", payment_id="pay_456", signature=expected
    )
    assert not provider.verify_checkout_signature(
        order_id="order_wrong", payment_id="pay_456", signature=expected
    )


def test_fake_provider_webhook_signature_and_parser() -> None:
    provider = FakePaymentProvider("test-secret")
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_1",
                    "order_id": "order_1",
                    "amount": 25000,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    body = json.dumps(payload, separators=(",", ":")).encode()
    signature = provider.sign_webhook(body)
    assert provider.verify_webhook_signature(body=body, signature=signature)
    event = provider.parse_webhook(payload)
    assert event.event_type == "payment.captured"
    assert event.order_id == "order_1"
    assert event.payment_id == "pay_1"
    assert event.amount_minor == 25000
