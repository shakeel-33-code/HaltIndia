from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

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


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def _bootstrap(
    client: TestClient,
    subject: str,
    display_name: str,
) -> tuple[dict[str, str], str]:
    headers = _headers(subject)
    user = client.post("/v1/me/bootstrap", headers=headers)
    assert user.status_code == 200
    profile = client.patch(
        "/v1/me/profile",
        headers=headers,
        json={"display_name": display_name},
    )
    assert profile.status_code == 200
    return headers, user.json()["id"]


def _approve_operator(
    client: TestClient,
    operator: dict[str, str],
    operator_id: str,
    admin: dict[str, str],
) -> None:
    profile = client.put(
        "/v1/me/operator-profile",
        headers=operator,
        json={
            "business_name": "NomadGrid Test Expeditions",
            "legal_name": "NomadGrid Test Expeditions Private Limited",
            "registration_number": f"REG-{operator_id[:8]}",
            "license_reference": "LIC-M13-TEST",
            "insurance_reference": "INS-M13-TEST",
            "insurance_expires_on": (datetime.now(UTC).date() + timedelta(days=365)).isoformat(),
            "website_url": "https://operator.example.test",
        },
    )
    assert profile.status_code == 200
    assert profile.json()["verification_state"] == "draft"

    submitted = client.post("/v1/me/operator-profile/submit", headers=operator)
    assert submitted.status_code == 200
    assert submitted.json()["verification_state"] == "pending"

    queue = client.get("/v1/admin/operators/review-queue", headers=admin)
    assert queue.status_code == 200
    assert any(item["user_id"] == operator_id for item in queue.json())

    approved = client.post(
        f"/v1/admin/operators/{operator_id}/review",
        headers=admin,
        json={"approve": True},
    )
    assert approved.status_code == 200
    assert approved.json()["verification_state"] == "approved"


def _create_publish_program(
    client: TestClient,
    *,
    operator: dict[str, str],
    admin: dict[str, str],
    slug: str,
    commerce_mode: str,
    price_minor: int | None = None,
) -> tuple[str, str]:
    body: dict[str, object] = {
        "slug": slug,
        "title": f"M13 {commerce_mode.replace('_', ' ').title()} Program",
        "summary": "A verified test program for the Milestone 13 commerce boundary.",
        "description": (
            "A structured test travel program with explicit operator verification, "
            "transaction responsibility, capacity and incident handling."
        ),
        "category": "adventure",
        "commerce_mode": commerce_mode,
        "primary_latitude": 15.2993,
        "primary_longitude": 74.1240,
        "route_context": "Western Ghats M13 test corridor",
        "duration_minutes": 360,
        "minimum_age": 12,
        "maximum_party_size": 8,
        "free_cancellation_hours_before": 24,
        "refund_percent_after_cutoff": 40,
    }
    if commerce_mode == "affiliate":
        body["external_booking_url"] = "https://partner.example.test/book?program=m13"

    created = client.post("/v1/me/programs", headers=operator, json=body)
    assert created.status_code == 201
    program_id = created.json()["id"]

    submitted = client.post(
        f"/v1/me/programs/{program_id}/submit",
        headers=operator,
    )
    assert submitted.status_code == 200
    assert submitted.json()["state"] == "submitted"

    reviewed = client.post(
        f"/v1/admin/programs/{program_id}/review",
        headers=admin,
        json={"approve": True},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["state"] == "approved"

    starts_at = datetime.now(UTC) + timedelta(days=10)
    departure_body: dict[str, object] = {
        "starts_at": starts_at.isoformat(),
        "ends_at": (starts_at + timedelta(hours=6)).isoformat(),
        "capacity": 4,
    }
    if commerce_mode == "marketplace_booking":
        departure_body.update(
            {
                "unit_price_minor": price_minor or 250_000,
                "currency": "INR",
            }
        )

    departure = client.post(
        f"/v1/me/programs/{program_id}/departures",
        headers=operator,
        json=departure_body,
    )
    assert departure.status_code == 201
    departure_id = departure.json()["id"]

    published = client.post(
        f"/v1/me/programs/{program_id}/publish",
        headers=operator,
    )
    assert published.status_code == 200
    assert published.json()["state"] == "published"
    return program_id, departure_id


def test_operator_verification_and_program_mode_boundaries() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        operator, operator_id = _bootstrap(
            client,
            "m13-operator-boundaries",
            "M13 Operator",
        )
        admin, admin_id = _bootstrap(client, "m13-admin-boundaries", "M13 Admin")
        _grant_role(admin_id, "admin")

        blocked = client.post(
            "/v1/me/programs",
            headers=operator,
            json={
                "slug": "m13-blocked-before-operator-approval",
                "title": "Blocked Program",
                "summary": "This program must not be creatable before operator approval.",
                "description": (
                    "Operator role and current verification are mandatory before "
                    "travel-program supply can be created."
                ),
                "category": "tour",
                "commerce_mode": "lead",
                "primary_latitude": 15.2993,
                "primary_longitude": 74.124,
                "duration_minutes": 180,
                "maximum_party_size": 10,
            },
        )
        assert blocked.status_code == 403

        _approve_operator(client, operator, operator_id, admin)

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM user_roles WHERE user_id=%s AND role='operator'",
                (operator_id,),
            )
            assert cursor.fetchone() is not None

        affiliate_without_url = client.post(
            "/v1/me/programs",
            headers=operator,
            json={
                "slug": "m13-affiliate-without-url",
                "title": "Invalid Affiliate",
                "summary": "An affiliate program without a handoff URL is invalid.",
                "description": (
                    "The commerce mode must explicitly identify the external "
                    "partner transaction handoff."
                ),
                "category": "tour",
                "commerce_mode": "affiliate",
                "primary_latitude": 15.29,
                "primary_longitude": 74.12,
                "duration_minutes": 180,
                "maximum_party_size": 10,
            },
        )
        assert affiliate_without_url.status_code == 422

        lead_id, _ = _create_publish_program(
            client,
            operator=operator,
            admin=admin,
            slug="m13-lead-boundary",
            commerce_mode="lead",
        )
        public = client.get(f"/v1/programs/{lead_id}")
        assert public.status_code == 200
        assert public.json()["payment_control"] == "operator"
        assert public.json()["refund_responsibility"] == "operator"


def test_lead_and_affiliate_handoffs_preserve_responsibility_and_privacy() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        operator, operator_id = _bootstrap(client, "m13-handoff-operator", "Handoff Operator")
        admin, admin_id = _bootstrap(client, "m13-handoff-admin", "Handoff Admin")
        traveller, _traveller_id = _bootstrap(
            client,
            "m13-handoff-traveller",
            "Handoff Traveller",
        )
        _grant_role(admin_id, "admin")
        _approve_operator(client, operator, operator_id, admin)

        lead_program_id, lead_departure_id = _create_publish_program(
            client,
            operator=operator,
            admin=admin,
            slug="m13-qualified-lead-program",
            commerce_mode="lead",
        )
        message = "Please contact me about accessibility and pickup arrangements."
        lead = client.post(
            f"/v1/me/programs/{lead_program_id}/lead",
            headers={**traveller, "X-Idempotency-Key": "m13-lead-idempotency-001"},
            json={"departure_id": lead_departure_id, "message": message},
        )
        assert lead.status_code == 201
        lead_id = lead.json()["id"]

        replay = client.post(
            f"/v1/me/programs/{lead_program_id}/lead",
            headers={**traveller, "X-Idempotency-Key": "m13-lead-idempotency-001"},
            json={"departure_id": lead_departure_id, "message": message},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == lead_id

        partner_leads = client.get("/v1/me/partner/leads", headers=operator)
        assert partner_leads.status_code == 200
        assert any(item["id"] == lead_id for item in partner_leads.json())

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT payload::text FROM outbox_events "
                "WHERE event_type='program.lead_created' AND aggregate_id=%s",
                (lead_id,),
            )
            payload = cursor.fetchone()[0]
            assert "accessibility and pickup" not in payload
            assert lead_program_id in payload

        affiliate_program_id, affiliate_departure_id = _create_publish_program(
            client,
            operator=operator,
            admin=admin,
            slug="m13-attributed-affiliate-program",
            commerce_mode="affiliate",
        )
        public_program = client.get(f"/v1/programs/{affiliate_program_id}")
        assert public_program.status_code == 200
        assert "external_booking_url" not in public_program.json()
        assert public_program.json()["payment_control"] == "affiliate_partner"

        referral = client.post(
            f"/v1/me/programs/{affiliate_program_id}/affiliate-referral",
            headers={**traveller, "X-Idempotency-Key": "m13-affiliate-ref-001"},
            json={"departure_id": affiliate_departure_id},
        )
        assert referral.status_code == 201
        target_url = referral.json()["target_url"]
        assert target_url.startswith("https://partner.example.test/book")
        assert "nomadgrid_ref=" in target_url

        referral_replay = client.post(
            f"/v1/me/programs/{affiliate_program_id}/affiliate-referral",
            headers={**traveller, "X-Idempotency-Key": "m13-affiliate-ref-001"},
            json={"departure_id": affiliate_departure_id},
        )
        assert referral_replay.status_code == 201
        assert referral_replay.json()["id"] == referral.json()["id"]


def test_marketplace_program_booking_capacity_payment_and_refund() -> None:
    provider = FakePaymentProvider("m13-fake-provider-secret")
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        payment_provider=provider,
    )
    with TestClient(app) as client:
        operator, operator_id = _bootstrap(
            client,
            "m13-marketplace-operator",
            "Marketplace Operator",
        )
        admin, admin_id = _bootstrap(client, "m13-marketplace-admin", "Marketplace Admin")
        first, _first_id = _bootstrap(client, "m13-marketplace-first", "First Traveller")
        second, _second_id = _bootstrap(client, "m13-marketplace-second", "Second Traveller")
        _grant_role(admin_id, "admin")
        _approve_operator(client, operator, operator_id, admin)

        program_id, departure_id = _create_publish_program(
            client,
            operator=operator,
            admin=admin,
            slug="m13-marketplace-booking-program",
            commerce_mode="marketplace_booking",
            price_minor=125_000,
        )

        booking = client.post(
            f"/v1/me/program-departures/{departure_id}/bookings",
            headers={**first, "X-Idempotency-Key": "m13-market-booking-001"},
            json={"participant_count": 3},
        )
        assert booking.status_code == 201
        assert booking.json()["total_minor"] == 375_000
        booking_id = booking.json()["id"]

        over_capacity = client.post(
            f"/v1/me/program-departures/{departure_id}/bookings",
            headers={**second, "X-Idempotency-Key": "m13-market-booking-002"},
            json={"participant_count": 2},
        )
        assert over_capacity.status_code == 409

        order = client.post(
            f"/v1/me/program-bookings/{booking_id}/payment-order",
            headers={**first, "X-Idempotency-Key": "m13-market-payment-order-001"},
        )
        assert order.status_code == 201
        assert order.json()["amount_minor"] == 375_000

        provider_order_id = order.json()["provider_order_id"]
        payment = provider.capture_order(provider_order_id)
        signature = provider.sign_checkout(
            order_id=provider_order_id,
            payment_id=payment.id,
        )
        verified = client.post(
            f"/v1/me/program-payment-orders/{order.json()['id']}/verify-checkout",
            headers=first,
            json={
                "provider_payment_id": payment.id,
                "provider_signature": signature,
            },
        )
        assert verified.status_code == 200
        assert verified.json()["status"] == "paid"

        bookings = client.get("/v1/me/program-bookings", headers=first)
        assert bookings.status_code == 200
        confirmed = next(item for item in bookings.json() if item["id"] == booking_id)
        assert confirmed["status"] == "confirmed"

        summary = client.get("/v1/me/partner/program-summary", headers=operator)
        assert summary.status_code == 200
        assert summary.json()["confirmed_booking_count"] == 1
        assert summary.json()["gross_booking_value_minor"] == 375_000

        cancelled = client.post(
            f"/v1/me/program-bookings/{booking_id}/cancel",
            headers={**first, "X-Idempotency-Key": "m13-market-refund-0001"},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        assert cancelled.json()["refund_amount_minor"] == 375_000
        assert cancelled.json()["provider_refund_id"].startswith("fake_refund_")

        released = client.post(
            f"/v1/me/program-departures/{departure_id}/bookings",
            headers={**second, "X-Idempotency-Key": "m13-market-booking-003"},
            json={"participant_count": 2},
        )
        assert released.status_code == 201

        incident = client.post(
            f"/v1/me/programs/{program_id}/incidents",
            headers=first,
            json={
                "booking_id": booking_id,
                "category": "refund",
                "severity": "medium",
                "description": "Test incident confirms refund escalation is auditable.",
            },
        )
        assert incident.status_code == 201
        incident_id = incident.json()["id"]

        queue = client.get("/v1/admin/programs/incidents", headers=admin)
        assert queue.status_code == 200
        assert any(item["id"] == incident_id for item in queue.json())

        resolved = client.post(
            f"/v1/admin/programs/incidents/{incident_id}/resolve",
            headers=admin,
            json={
                "state": "resolved",
                "resolution_note": "Refund verified and case closed.",
            },
        )
        assert resolved.status_code == 200
        assert resolved.json()["state"] == "resolved"


def test_operator_revision_invalidation_pauses_published_programs() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        operator, operator_id = _bootstrap(
            client,
            "m13-revision-operator",
            "Revision Operator",
        )
        admin, admin_id = _bootstrap(client, "m13-revision-admin", "Revision Admin")
        _grant_role(admin_id, "admin")
        _approve_operator(client, operator, operator_id, admin)

        program_id, _departure_id = _create_publish_program(
            client,
            operator=operator,
            admin=admin,
            slug="m13-revision-sensitive-program",
            commerce_mode="lead",
        )
        assert client.get(f"/v1/programs/{program_id}").status_code == 200

        changed = client.put(
            "/v1/me/operator-profile",
            headers=operator,
            json={
                "business_name": "NomadGrid Revised Expeditions",
                "legal_name": "NomadGrid Revised Expeditions Private Limited",
                "registration_number": f"REG-{operator_id[:8]}-R2",
                "license_reference": "LIC-M13-R2",
                "insurance_reference": "INS-M13-R2",
                "insurance_expires_on": (
                    datetime.now(UTC).date() + timedelta(days=400)
                ).isoformat(),
                "website_url": "https://revised-operator.example.test",
            },
        )
        assert changed.status_code == 200
        assert changed.json()["verification_state"] == "draft"
        assert client.get(f"/v1/programs/{program_id}").status_code == 404

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM user_roles WHERE user_id=%s AND role='operator'",
                (operator_id,),
            )
            assert cursor.fetchone() is None
            cursor.execute(
                "SELECT state FROM travel_programs WHERE id=%s",
                (program_id,),
            )
            assert cursor.fetchone()[0] == "paused"
