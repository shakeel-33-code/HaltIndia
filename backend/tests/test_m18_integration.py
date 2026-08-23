from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.payments.fake import FakePaymentProvider
from test_booking_integration import _setup_bookable_inventory


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def test_commercial_snapshot_ledger_refund_settlement_and_invoice() -> None:
    provider = FakePaymentProvider("m18-payments-secret")
    app = create_app(DevelopmentHeaderAuthenticator(), payment_provider=provider)
    with TestClient(app) as client:
        admin_headers = {
            "X-Dev-Auth-Subject": "m18-admin",
            "X-Dev-Auth-Email": "m18-admin@example.test",
        }
        admin = client.post("/v1/me/bootstrap", headers=admin_headers)
        assert admin.status_code == 200
        admin_id = admin.json()["id"]
        _grant_role(admin_id, "admin")

        (
            host_headers,
            traveller_headers,
            listing_id,
            inventory_id,
            vehicle_id,
            starts_at,
            ends_at,
        ) = _setup_bookable_inventory(client)
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        host_id = host.json()["id"]

        price = client.put(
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
        assert price.status_code == 200

        policy = client.post(
            "/v1/admin/commercial/policies",
            headers=admin_headers,
            json={
                "resource_type": "parking",
                "version": 2,
                "traveller_fee_bps": 1000,
                "supplier_fee_bps": 500,
                "tax_bps": 1800,
                "free_cancellation_hours_before": 24,
                "refund_percent_after_cutoff": 80,
                "refund_percent_after_start": 0,
                "settlement_hold_hours": 0,
            },
        )
        assert policy.status_code == 201

        hold = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "m18-hold-0001"},
            json={
                "inventory_unit_id": inventory_id,
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
            },
        )
        assert hold.status_code == 201
        booking = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "m18-booking-0001"},
            json={"hold_id": hold.json()["id"], "vehicle_id": vehicle_id},
        )
        assert booking.status_code == 201
        booking_id = booking.json()["id"]

        quote = client.get(
            f"/v1/me/bookings/{booking_id}/commercial-quote",
            headers=traveller_headers,
        )
        assert quote.status_code == 200
        body = quote.json()
        assert body["base_amount_minor"] == 15000
        assert body["traveller_fee_minor"] == 1500
        assert body["tax_minor"] == 2700
        assert body["total_minor"] == 19200

        order = client.post(
            f"/v1/me/bookings/{booking_id}/payment-order",
            headers={**traveller_headers, "X-Idempotency-Key": "m18-payment-order-0001"},
        )
        assert order.status_code == 201
        assert order.json()["amount_minor"] == 19200
        payment = provider.capture_order(order.json()["provider_order_id"])
        verified = client.post(
            f"/v1/me/payment-orders/{order.json()['id']}/verify-checkout",
            headers=traveller_headers,
            json={
                "provider_payment_id": payment.id,
                "provider_signature": provider.sign_checkout(
                    order_id=payment.order_id,
                    payment_id=payment.id,
                ),
            },
        )
        assert verified.status_code == 200

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT supplier_net_minor,platform_net_minor,tax_minor,gross_collected_minor "
                "FROM booking_commercial_snapshots WHERE booking_id=%s",
                (booking_id,),
            )
            assert cursor.fetchone() == (14250, 2250, 2700, 19200)
            cursor.execute(
                "SELECT COALESCE(SUM(CASE WHEN direction='debit' THEN amount_minor END),0),"
                "COALESCE(SUM(CASE WHEN direction='credit' THEN amount_minor END),0) "
                "FROM financial_entries fe JOIN financial_journals fj ON fj.id=fe.journal_id "
                "WHERE fj.booking_id=%s AND fj.journal_type='capture'",
                (booking_id,),
            )
            assert cursor.fetchone() == (19200, 19200)
            cursor.execute(
                "SELECT earned_minor,refunded_minor,state FROM supplier_earnings "
                "WHERE booking_id=%s",
                (booking_id,),
            )
            assert cursor.fetchone() == (14250, 0, "pending")

        refund = client.post(
            f"/v1/me/bookings/{booking_id}/refunds",
            headers={**traveller_headers, "X-Idempotency-Key": "m18-refund-request-0001"},
            json={"amount_minor": 1920, "reason": "commercial regression"},
        )
        assert refund.status_code == 201
        assert refund.json()["status"] == "processed"

        account = client.put(
            "/v1/me/host/finance/account",
            headers=host_headers,
            json={"destination_reference": "provider-recipient://host-m18"},
        )
        assert account.status_code == 200
        assert account.json()["state"] == "pending"
        verified_account = client.post(
            f"/v1/admin/commercial/suppliers/{host_id}/verify",
            headers=admin_headers,
        )
        assert verified_account.status_code == 200
        assert verified_account.json()["state"] == "verified"

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE supplier_earnings SET available_at=now()-interval '1 minute' "
                "WHERE booking_id=%s",
                (booking_id,),
            )
            connection.commit()

        run = client.post("/v1/admin/commercial/settlements/run", headers=admin_headers)
        assert run.status_code == 201
        assert run.json()["payout_count"] == 1
        payouts = client.get("/v1/admin/commercial/payouts", headers=admin_headers)
        assert payouts.status_code == 200
        payout = payouts.json()[0]
        assert payout["amount_minor"] == 12825
        assert payout["status"] == "pending_external"

        confirmed = client.post(
            f"/v1/admin/commercial/payouts/{payout['id']}/confirm",
            headers=admin_headers,
            json={"external_reference": "bank-transfer://m18-0001"},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "paid"

        invoice = client.post(
            "/v1/admin/commercial/invoices",
            headers=admin_headers,
            json={
                "booking_id": booking_id,
                "document_type": "invoice",
                "document_number": "NG-M18-0001",
            },
        )
        assert invoice.status_code == 201

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT refunded_minor,state FROM supplier_earnings WHERE booking_id=%s",
                (booking_id,),
            )
            assert cursor.fetchone() == (1425, "settled")
            try:
                cursor.execute(
                    "UPDATE booking_commercial_snapshots SET platform_net_minor=0 "
                    "WHERE booking_id=%s",
                    (booking_id,),
                )
            except psycopg.errors.RaiseException:
                connection.rollback()
            else:
                raise AssertionError("commercial snapshots must be immutable")
