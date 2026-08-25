from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.payments.fake import FakePaymentProvider


def _headers(subject: str) -> dict[str, str]:
    return {"X-Dev-Auth-Subject": subject, "X-Dev-Auth-Email": f"{subject}@example.test"}


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _bootstrap(client: TestClient, subject: str) -> tuple[dict[str, str], str]:
    headers = _headers(subject)
    response = client.post("/v1/me/bootstrap", headers=headers)
    assert response.status_code == 200
    return headers, response.json()["id"]


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def test_professional_subscription_invoice_checkout_lifecycle() -> None:
    payment = FakePaymentProvider()
    app = create_app(DevelopmentHeaderAuthenticator(), payment_provider=payment)
    with TestClient(app) as client:
        admin, admin_id = _bootstrap(client, "m26-admin")
        host, host_id = _bootstrap(client, "m26-host")
        _grant_role(admin_id, "admin")
        _grant_role(host_id, "host")

        plan = client.post(
            "/v1/admin/billing/professional-plans",
            headers=admin,
            json={
                "code": "pro-ops",
                "name": "Professional Operations",
                "description": "M26 professional subscription test plan",
                "price_minor": 150000,
                "currency": "INR",
                "period_days": 30,
                "entitlements": {"team_seats": 5, "priority_support": True},
            },
        )
        assert plan.status_code == 201
        plan_id = plan.json()["id"]
        activated = client.patch(
            f"/v1/admin/billing/professional-plans/{plan_id}/state",
            headers=admin,
            json={"state": "active"},
        )
        assert activated.status_code == 200

        organization = client.post(
            "/v1/me/professional/organizations",
            headers=host,
            json={"name": "M26 Operator"},
        )
        assert organization.status_code == 201
        organization_id = organization.json()["id"]

        profile = client.post(
            f"/v1/me/billing/professional/organizations/{organization_id}/plans/pro-ops",
            headers=host,
        )
        assert profile.status_code == 201
        assert profile.json()["state"] == "pending_payment"
        profile_id = profile.json()["id"]

        invoices = client.get(
            f"/v1/me/billing/profiles/{profile_id}/invoices",
            headers=host,
        )
        assert invoices.status_code == 200
        assert len(invoices.json()) == 1
        invoice_id = invoices.json()[0]["id"]
        assert invoices.json()[0]["state"] == "due"

        checkout = client.post(
            f"/v1/me/billing/invoices/{invoice_id}/checkout",
            headers={**host, "X-Idempotency-Key": "m26-professional-checkout"},
        )
        assert checkout.status_code == 201
        order_id = checkout.json()["provider_order_id"]
        provider_payment = payment.capture_order(order_id)
        signature = payment.sign_checkout(order_id=order_id, payment_id=provider_payment.id)

        verified = client.post(
            f"/v1/me/billing/checkouts/{checkout.json()['id']}/verify",
            headers=host,
            json={
                "provider_payment_id": provider_payment.id,
                "provider_signature": signature,
            },
        )
        assert verified.status_code == 200
        assert verified.json()["state"] == "active"
        assert verified.json()["current_period_end"] is not None
        assert verified.json()["next_invoice_at"] is not None

        paid_invoices = client.get(
            f"/v1/me/billing/profiles/{profile_id}/invoices",
            headers=host,
        )
        assert paid_invoices.status_code == 200
        assert paid_invoices.json()[0]["state"] == "paid"

        cancelled = client.post(
            f"/v1/me/billing/profiles/{profile_id}/cancel-at-period-end",
            headers=host,
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["state"] == "cancel_at_period_end"

        scan = client.post("/v1/admin/billing/scan", headers=admin)
        assert scan.status_code == 200
        assert scan.json()["profiles_expired"] == 0
