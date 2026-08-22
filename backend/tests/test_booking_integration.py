from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _headers(subject: str) -> dict[str, str]:
    return {
        "X-Dev-Auth-Subject": subject,
        "X-Dev-Auth-Email": f"{subject}@example.test",
    }


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id, role) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )


def _setup_bookable_inventory(
    client: TestClient,
) -> tuple[dict[str, str], dict[str, str], str, str, str, datetime, datetime]:
    host_headers = _headers("booking-host")
    traveller_headers = _headers("booking-traveller")
    admin_headers = _headers("booking-admin")
    host = client.post("/v1/me/bootstrap", headers=host_headers)
    assert host.status_code == 200
    assert (
        client.post("/v1/me/roles", headers=host_headers, json={"role": "host"}).status_code
        == 200
    )
    admin = client.post("/v1/me/bootstrap", headers=admin_headers)
    assert admin.status_code == 200
    _grant_role(admin.json()["id"], "admin")
    assert client.post("/v1/me/bootstrap", headers=traveller_headers).status_code == 200

    prop = client.post(
        "/v1/me/properties",
        headers=host_headers,
        json={
            "name": "Booking Test Property",
            "property_type": "parking_facility",
            "address_line1": "1 Booking Road",
            "city": "Dindigul",
            "region": "Tamil Nadu",
            "country_code": "IN",
            "latitude": 10.3673,
            "longitude": 77.9803,
            "timezone": "Asia/Kolkata",
        },
    )
    assert prop.status_code == 201
    listing = client.post(
        f"/v1/me/properties/{prop.json()['id']}/listings",
        headers=host_headers,
        json={
            "title": "Bookable parking",
            "parking_type": "open_lot",
            "max_height_cm": 300,
            "max_width_cm": 260,
            "max_length_cm": 700,
            "max_weight_kg": 5000,
            "gate_width_cm": 250,
        },
    )
    assert listing.status_code == 201
    listing_id = listing.json()["id"]
    assert (
        client.post(f"/v1/me/listings/{listing_id}/submit", headers=host_headers).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/admin/listings/{listing_id}/approve",
            headers=admin_headers,
            json={"reason": "ok"},
        ).status_code
        == 200
    )
    assert (
        client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers).status_code
        == 200
    )
    inventory = client.post(
        f"/v1/me/listings/{listing_id}/inventory",
        headers=host_headers,
        json={"label": "Bay A"},
    )
    assert inventory.status_code == 201
    inventory_id = inventory.json()["id"]

    future = datetime.now(UTC) + timedelta(days=2)
    weekday = future.astimezone(ZoneInfo("Asia/Kolkata")).weekday()
    assert (
        client.put(
            f"/v1/me/inventory/{inventory_id}/availability",
            headers=host_headers,
            json={
                "rules": [
                    {
                        "weekday": weekday,
                        "start_local": "00:00:00",
                        "end_local": "00:00:00",
                    }
                ]
            },
        ).status_code
        == 204
    )
    starts_at = future.replace(hour=15, minute=0, second=0, microsecond=0)
    ends_at = starts_at + timedelta(hours=3)

    vehicle = client.post(
        "/v1/me/vehicles",
        headers=traveller_headers,
        json={
            "kind": "car",
            "height_cm": 170,
            "width_cm": 190,
            "length_cm": 450,
            "weight_kg": 1600,
        },
    )
    assert vehicle.status_code == 201
    return (
        host_headers,
        traveller_headers,
        listing_id,
        inventory_id,
        vehicle.json()["id"],
        starts_at,
        ends_at,
    )


def test_hold_converts_atomically_to_booking_and_cancel_releases_inventory() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        (
            host_headers,
            traveller_headers,
            listing_id,
            inventory_id,
            vehicle_id,
            starts_at,
            ends_at,
        ) = _setup_bookable_inventory(client)
        hold_payload = {
            "inventory_unit_id": inventory_id,
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        }
        hold = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "booking-hold-0001"},
            json=hold_payload,
        )
        assert hold.status_code == 201
        booking = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "booking-create-0001"},
            json={"hold_id": hold.json()["id"], "vehicle_id": vehicle_id},
        )
        assert booking.status_code == 201
        assert booking.json()["status"] == "pending_payment"

        replay = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "booking-create-0001"},
            json={"hold_id": hold.json()["id"], "vehicle_id": vehicle_id},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == booking.json()["id"]

        converted_hold = client.get(
            f"/v1/me/holds/{hold.json()['id']}", headers=traveller_headers
        )
        assert converted_hold.status_code == 200
        assert converted_hold.json()["status"] == "converted"
        assert (
            client.delete(f"/v1/me/holds/{hold.json()['id']}", headers=traveller_headers).status_code
            == 404
        )

        other = _headers("booking-other")
        assert client.post("/v1/me/bootstrap", headers=other).status_code == 200
        assert (
            client.get(f"/v1/me/bookings/{booking.json()['id']}", headers=other).status_code
            == 404
        )
        conflicting = client.post(
            "/v1/me/holds",
            headers={**other, "X-Idempotency-Key": "booking-hold-0002"},
            json=hold_payload,
        )
        assert conflicting.status_code == 409

        host_view = client.get("/v1/me/host/bookings", headers=host_headers)
        assert host_view.status_code == 200
        assert [item["id"] for item in host_view.json()] == [booking.json()["id"]]
        host_detail = client.get(
            f"/v1/me/host/bookings/{booking.json()['id']}", headers=host_headers
        )
        assert host_detail.status_code == 200

        assert (
            client.post(
                f"/v1/me/bookings/{booking.json()['id']}/cancel",
                headers=traveller_headers,
            ).status_code
            == 204
        )
        after_cancel = client.post(
            "/v1/me/holds",
            headers={**other, "X-Idempotency-Key": "booking-hold-0003"},
            json=hold_payload,
        )
        assert after_cancel.status_code == 201

        availability = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params={"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        assert availability.status_code == 200
        assert availability.json()[0]["available"] is False


def test_unknown_compatibility_requires_explicit_acknowledgement() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        _, traveller_headers, _, inventory_id, _, starts_at, ends_at = _setup_bookable_inventory(
            client
        )
        unknown_vehicle = client.post(
            "/v1/me/vehicles", headers=traveller_headers, json={"kind": "car"}
        )
        assert unknown_vehicle.status_code == 201
        hold = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "unknown-hold-0001"},
            json={
                "inventory_unit_id": inventory_id,
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
            },
        )
        assert hold.status_code == 201
        denied = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "unknown-booking-0001"},
            json={"hold_id": hold.json()["id"], "vehicle_id": unknown_vehicle.json()["id"]},
        )
        assert denied.status_code == 409
        assert denied.json()["error"]["code"] == "COMPATIBILITY_ACK_REQUIRED"
        accepted = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "unknown-booking-0002"},
            json={
                "hold_id": hold.json()["id"],
                "vehicle_id": unknown_vehicle.json()["id"],
                "acknowledge_unknown_compatibility": True,
            },
        )
        assert accepted.status_code == 201


def test_incompatible_vehicle_cannot_convert_hold() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        _, traveller_headers, _, inventory_id, _, starts_at, ends_at = _setup_bookable_inventory(
            client
        )
        oversized = client.post(
            "/v1/me/vehicles",
            headers=traveller_headers,
            json={
                "kind": "motorhome",
                "height_cm": 400,
                "width_cm": 300,
                "length_cm": 900,
                "weight_kg": 7000,
            },
        )
        assert oversized.status_code == 201
        hold = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "incompatible-hold-0001"},
            json={
                "inventory_unit_id": inventory_id,
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
            },
        )
        assert hold.status_code == 201
        denied = client.post(
            "/v1/me/bookings",
            headers={**traveller_headers, "X-Idempotency-Key": "incompatible-booking-0001"},
            json={"hold_id": hold.json()["id"], "vehicle_id": oversized.json()["id"]},
        )
        assert denied.status_code == 409
        assert denied.json()["error"]["code"] == "VEHICLE_INCOMPATIBLE"
