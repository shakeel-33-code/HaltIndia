from __future__ import annotations

import json
import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.payments.fake import FakePaymentProvider
from test_booking_integration import _headers, _setup_bookable_inventory


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _create_payable_booking(
    client: TestClient,
    *,
    scenario: str,
) -> tuple[dict[str, str], str]:
    (
        host_headers,
        traveller_headers,
        listing_id,
        inventory_id,
        vehicle_id,
        starts_at,
        ends_at,
    ) = _setup_bookable_inventory(client)
    pricing = client.put(
        f"/v1/me/listings/{listing_id}/pricing",
        headers=host_headers,
        json={
            "currency": "INR",
            "billing_unit": "hour",
            "unit_price_minor": 5000,
            "minimum_units": 1,
            "status": "active",
        },
    )
    assert pricing.status_code == 200
    hold = client.post(
        "/v1/me/holds",
        headers={**traveller_headers, "X-Idempotency-Key": f"payments-hold-{scenario}"},
        json={
            "inventory_unit_id": inventory_id,
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        },
    )
    assert hold.status_code == 201
    booking = client.post(
        "/v1/me/bookings",
        headers={**traveller_headers, "X-Idempotency-Key": f"payments-booking-{scenario}"},
        json={"hold_id": hold.json()["id"], "vehicle_id": vehicle_id},
    )
    assert booking.status_code == 201
    return traveller_headers, booking.json()["id"]


def test_capture_confirms_booking_and_full_refund_releases_allocation() -> None:
    provider = FakePaymentProvider("payments-test-secret")
    app = create_app(DevelopmentHeaderAuthenticator(), payment_provider=provider)
    with TestClient(app) as client:
        traveller_headers, booking_id = _create_payable_booking(client, scenario="capture-refund")
        order = client.post(
            f"/v1/me/bookings/{booking_id}/payment-order",
            headers={**traveller_headers, "X-Idempotency-Key": "payment-order-0001"},
        )
        assert order.status_code == 201
        assert order.json()["amount_minor"] == 15000
        replay = client.post(
            f"/v1/me/bookings/{booking_id}/payment-order",
            headers={**traveller_headers, "X-Idempotency-Key": "payment-order-0001"},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == order.json()["id"]

        payment = provider.capture_order(order.json()["provider_order_id"])
        bad = client.post(
            f"/v1/me/payment-orders/{order.json()['id']}/verify-checkout",
            headers=traveller_headers,
            json={"provider_payment_id": payment.id, "provider_signature": "0" * 64},
        )
        assert bad.status_code == 400
        verified = client.post(
            f"/v1/me/payment-orders/{order.json()['id']}/verify-checkout",
            headers=traveller_headers,
            json={
                "provider_payment_id": payment.id,
                "provider_signature": provider.sign_checkout(
                    order_id=payment.order_id, payment_id=payment.id
                ),
            },
        )
        assert verified.status_code == 200
        assert verified.json()["status"] == "paid"
        confirmed = client.get(f"/v1/me/bookings/{booking_id}", headers=traveller_headers)
        assert confirmed.json()["status"] == "confirmed"

        partial = client.post(
            f"/v1/me/bookings/{booking_id}/refunds",
            headers={**traveller_headers, "X-Idempotency-Key": "refund-request-0001"},
            json={"amount_minor": 5000, "reason": "partial"},
        )
        assert partial.status_code == 201
        assert partial.json()["status"] == "processed"
        still_confirmed = client.get(f"/v1/me/bookings/{booking_id}", headers=traveller_headers)
        assert still_confirmed.json()["status"] == "confirmed"

        final_refund = client.post(
            f"/v1/me/bookings/{booking_id}/refunds",
            headers={**traveller_headers, "X-Idempotency-Key": "refund-request-0002"},
            json={"reason": "remaining"},
        )
        assert final_refund.status_code == 201
        assert final_refund.json()["amount_minor"] == 10000
        cancelled = client.get(f"/v1/me/bookings/{booking_id}", headers=traveller_headers)
        assert cancelled.json()["status"] == "cancelled"

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT entry_type, amount_minor FROM payment_ledger_entries "
                "WHERE booking_id=%s ORDER BY created_at, id",
                (booking_id,),
            )
            assert cursor.fetchall() == [
                ("payment_captured", 15000),
                ("refund_processed", 5000),
                ("refund_processed", 10000),
            ]


def test_signed_webhook_is_deduplicated_and_wrong_money_cannot_confirm() -> None:
    provider = FakePaymentProvider("payments-webhook-secret")
    app = create_app(DevelopmentHeaderAuthenticator(), payment_provider=provider)
    with TestClient(app) as client:
        traveller_headers, booking_id = _create_payable_booking(client, scenario="webhook")
        order = client.post(
            f"/v1/me/bookings/{booking_id}/payment-order",
            headers={**traveller_headers, "X-Idempotency-Key": "payment-order-0002"},
        )
        assert order.status_code == 201

        wrong_payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "fake_payment_wrong",
                        "order_id": order.json()["provider_order_id"],
                        "amount": 1,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
        wrong_body = json.dumps(wrong_payload, separators=(",", ":")).encode()
        wrong = client.post(
            "/v1/payments/webhooks/fake",
            headers={
                "X-Razorpay-Signature": provider.sign_webhook(wrong_body),
                "X-Razorpay-Event-Id": "evt-wrong-money-1",
                "Content-Type": "application/json",
            },
            content=wrong_body,
        )
        assert wrong.status_code == 409
        assert wrong.json()["error"]["code"] == "PAYMENT_AMOUNT_MISMATCH"

        payment = provider.capture_order(order.json()["provider_order_id"])
        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment.id,
                        "order_id": payment.order_id,
                        "amount": payment.amount_minor,
                        "currency": payment.currency,
                        "status": "captured",
                    }
                }
            },
        }
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = {
            "X-Razorpay-Signature": provider.sign_webhook(body),
            "X-Razorpay-Event-Id": "evt-capture-1",
            "Content-Type": "application/json",
        }
        first = client.post("/v1/payments/webhooks/fake", headers=headers, content=body)
        second = client.post("/v1/payments/webhooks/fake", headers=headers, content=body)
        assert first.status_code == 204
        assert second.status_code == 204
        confirmed = client.get(f"/v1/me/bookings/{booking_id}", headers=traveller_headers)
        assert confirmed.json()["status"] == "confirmed"

        other = _headers("payment-other-traveller")
        assert client.post("/v1/me/bootstrap", headers=other).status_code == 200
        hidden = client.get(f"/v1/me/bookings/{booking_id}/payment-order", headers=other)
        assert hidden.status_code == 404

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM payment_ledger_entries "
                "WHERE booking_id=%s AND entry_type='payment_captured'",
                (booking_id,),
            )
            assert cursor.fetchone() == (1,)
            cursor.execute(
                "SELECT COUNT(*) FROM payment_webhook_events "
                "WHERE provider='fake' AND event_id='evt-capture-1'"
            )
            assert cursor.fetchone() == (1,)
