from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.payments.fake import FakePaymentProvider


def _headers(subject: str) -> dict[str, str]:
    return {
        "X-Dev-Auth-Subject": subject,
        "X-Dev-Auth-Email": f"{subject}@example.test",
    }


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _bootstrap(client: TestClient, subject: str) -> tuple[dict[str, str], str]:
    headers = _headers(subject)
    user = client.post("/v1/me/bootstrap", headers=headers)
    assert user.status_code == 200
    return headers, user.json()["id"]


def _grant_admin(user_id: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,'admin') ON CONFLICT DO NOTHING",
            (user_id,),
        )
        connection.commit()


def test_membership_checkout_entitlements_and_retention_artifacts() -> None:
    payment = FakePaymentProvider()
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        payment_provider=payment,
    )
    with TestClient(app) as client:
        admin, admin_id = _bootstrap(client, "m22-admin")
        traveller, _traveller_id = _bootstrap(client, "m22-traveller")
        _grant_admin(admin_id)

        plan = client.post(
            "/v1/admin/membership/plans",
            headers=admin,
            json={
                "code": "frequent-traveller",
                "name": "Frequent Traveller",
                "description": "Offline and partner-access benefits for frequent travellers.",
                "price_minor": 49900,
                "currency": "INR",
                "period_days": 365,
                "entitlements": {
                    "premium_offline": True,
                    "priority_support": True,
                    "roadside_partner_access": True,
                    "partner_discount_access": True,
                },
            },
        )
        assert plan.status_code == 201
        plan_id = plan.json()["id"]
        activated_plan = client.patch(
            f"/v1/admin/membership/plans/{plan_id}/state",
            headers=admin,
            json={"state": "active"},
        )
        assert activated_plan.status_code == 200

        plans = client.get("/v1/membership/plans")
        assert plans.status_code == 200
        assert any(item["code"] == "frequent-traveller" for item in plans.json())

        checkout = client.post(
            "/v1/me/membership/plans/frequent-traveller/checkout",
            headers={**traveller, "X-Idempotency-Key": "m22-member-checkout-001"},
        )
        assert checkout.status_code == 201
        provider_order_id = checkout.json()["provider_order_id"]
        provider_payment = payment.capture_order(provider_order_id)
        signature = payment.sign_checkout(
            order_id=provider_order_id,
            payment_id=provider_payment.id,
        )
        verified = client.post(
            f"/v1/me/membership/checkouts/{checkout.json()['id']}/verify",
            headers=traveller,
            json={
                "provider_payment_id": provider_payment.id,
                "provider_signature": signature,
            },
        )
        assert verified.status_code == 200
        assert verified.json()["state"] == "active"
        assert verified.json()["entitlements"]["premium_offline"] is True

        collection = client.post(
            "/v1/me/retention/collections",
            headers=traveller,
            json={"name": "Next routes", "description": "Places to revisit and plan."},
        )
        assert collection.status_code == 201

        journal = client.post(
            "/v1/me/retention/journal",
            headers=traveller,
            json={
                "title": "Pilot notes",
                "body": "Useful route and facility notes for the next journey.",
                "expense_minor": 12500,
                "currency": "INR",
            },
        )
        assert journal.status_code == 201

        summary = client.get("/v1/me/retention/summary", headers=traveller)
        assert summary.status_code == 200
        assert summary.json()["active_membership"] is True
        assert summary.json()["saved_collections"] == 1
        assert summary.json()["journal_entries"] == 1

        cancelled = client.post("/v1/me/membership/cancel-at-period-end", headers=traveller)
        assert cancelled.status_code == 200
        assert cancelled.json()["state"] == "cancel_at_period_end"
