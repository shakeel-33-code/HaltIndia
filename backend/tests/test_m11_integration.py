from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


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


def test_inclusive_stay_privacy_verification_and_request_booking() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host = _headers("m11-host")
    traveller = _headers("m11-traveller")
    moderator = _headers("m11-moderator")

    with TestClient(app) as client:
        host_user = client.post("/v1/me/bootstrap", headers=host).json()
        traveller_user = client.post("/v1/me/bootstrap", headers=traveller).json()
        moderator_user = client.post("/v1/me/bootstrap", headers=moderator).json()
        _grant_role(host_user["id"], "host")
        _grant_role(moderator_user["id"], "moderator")

        property_response = client.post(
            "/v1/me/properties",
            headers=host,
            json={
                "name": "M11 Household",
                "property_type": "residential",
                "address_line1": "42 Private Lane",
                "locality": "Test Locality",
                "city": "Pune",
                "region": "Maharashtra",
                "postal_code": "411001",
                "country_code": "IN",
                "latitude": 18.52043,
                "longitude": 73.85674,
                "timezone": "Asia/Kolkata",
            },
        )
        assert property_response.status_code == 201
        property_id = property_response.json()["id"]

        stay_response = client.post(
            f"/v1/me/properties/{property_id}/stays",
            headers=host,
            json={
                "title": "Quiet Pune homestay",
                "description": "A private household room with disclosed facilities.",
                "stay_type": "homestay",
                "quality_tier": "essential",
                "arrival_instructions": "Use the marked gate after confirmation.",
            },
        )
        assert stay_response.status_code == 201
        stay_id = stay_response.json()["id"]

        assert (
            client.put(
                f"/v1/me/stays/{stay_id}/quality",
                headers=host,
                json={
                    "secure_access": True,
                    "sleeping_area_clean": True,
                    "sanitation_usable": True,
                    "room_privacy": "private",
                    "bathroom_privacy": "private",
                    "climate_comfort": "fan",
                    "local_support_available": True,
                    "limitations": "No lift.",
                },
            ).status_code
            == 204
        )
        assert (
            client.put(
                f"/v1/me/stays/{stay_id}/policies",
                headers=host,
                json={
                    "check_in_from": "14:00:00",
                    "check_out_by": "11:00:00",
                    "minimum_nights": 1,
                    "maximum_nights": 10,
                    "booking_mode": "request",
                    "host_response_hours": 24,
                    "free_cancellation_hours_before": 24,
                    "refund_percent_after_cutoff": 50,
                    "refund_percent_after_checkin": 0,
                },
            ).status_code
            == 204
        )
        assert (
            client.put(
                f"/v1/me/stays/{stay_id}/pricing",
                headers=host,
                json={"currency": "INR", "nightly_rate_minor": 250000, "status": "active"},
            ).status_code
            == 204
        )
        inventory = client.post(
            f"/v1/me/stays/{stay_id}/inventory",
            headers=host,
            json={
                "label": "Room 1",
                "max_guests": 2,
                "room_privacy": "private",
                "bathroom_access": "private",
                "bedroom_count": 1,
                "beds": [{"bed_type": "double", "quantity": 1}],
            },
        )
        assert inventory.status_code == 201
        inventory_id = inventory.json()["id"]

        submitted = client.post(f"/v1/me/stays/{stay_id}/submit", headers=host)
        assert submitted.status_code == 200
        assert submitted.json()["verification_state"] == "pending"

        invisible = client.get(
            "/v1/search/stays/nearby?lat=18.52043&lon=73.85674&radius_km=2"
        )
        assert invisible.status_code == 200
        assert invisible.json()["items"] == []

        approved = client.post(
            f"/v1/admin/stays/{stay_id}/approve",
            headers=moderator,
            json={"reason": "Evidence reviewed."},
        )
        assert approved.status_code == 204
        assert client.post(f"/v1/me/stays/{stay_id}/publish", headers=host).status_code == 200

        search = client.get(
            "/v1/search/stays/nearby?lat=18.52043&lon=73.85674&radius_km=2"
        )
        assert search.status_code == 200
        item = search.json()["items"][0]
        assert item["stay_id"] == stay_id
        assert item["latitude"] == 18.52
        assert item["longitude"] == 73.86
        assert "address_line1" not in item
        assert "arrival_instructions" not in item

        starts = datetime.now(UTC) + timedelta(days=14)
        ends = starts + timedelta(days=2)
        hold = client.post(
            "/v1/me/holds",
            headers={**traveller, "X-Idempotency-Key": "m11-stay-hold-0001"},
            json={
                "inventory_unit_id": inventory_id,
                "starts_at": starts.isoformat(),
                "ends_at": ends.isoformat(),
            },
        )
        assert hold.status_code == 201

        booking = client.post(
            "/v1/me/bookings",
            headers={**traveller, "X-Idempotency-Key": "m11-stay-booking-0001"},
            json={"hold_id": hold.json()["id"], "guest_count": 2},
        )
        assert booking.status_code == 201
        assert booking.json()["status"] == "pending_host"
        assert booking.json()["vehicle_id"] is None
        booking_id = booking.json()["id"]

        before_confirmation = client.get(
            f"/v1/me/bookings/{booking_id}/arrival", headers=traveller
        )
        assert before_confirmation.status_code == 404

        accepted = client.post(
            f"/v1/me/host/bookings/{booking_id}/accept",
            headers=host,
        )
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "pending_payment"

        over_capacity_hold = client.post(
            "/v1/me/holds",
            headers={**traveller, "X-Idempotency-Key": "m11-stay-hold-0002"},
            json={
                "inventory_unit_id": inventory_id,
                "starts_at": (starts + timedelta(days=3)).isoformat(),
                "ends_at": (ends + timedelta(days=3)).isoformat(),
            },
        )
        assert over_capacity_hold.status_code == 201
        over_capacity = client.post(
            "/v1/me/bookings",
            headers={**traveller, "X-Idempotency-Key": "m11-stay-booking-0002"},
            json={"hold_id": over_capacity_hold.json()["id"], "guest_count": 3},
        )
        assert over_capacity.status_code == 409
        assert over_capacity.json()["error"]["code"] == "STAY_CAPACITY_EXCEEDED"

        assert traveller_user["id"] == booking.json()["traveller_user_id"]
