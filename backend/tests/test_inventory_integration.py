from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4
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


def _published_listing(client: TestClient, host_headers: dict[str, str]) -> str:
    admin_headers = _headers("inventory-admin")
    admin = client.post("/v1/me/bootstrap", headers=admin_headers)
    assert admin.status_code == 200
    _grant_role(admin.json()["id"], "admin")

    prop = client.post(
        "/v1/me/properties",
        headers=host_headers,
        json={
            "name": "Inventory Test Property",
            "property_type": "parking_facility",
            "address_line1": "1 Test Road",
            "city": "Dindigul",
            "region": "Tamil Nadu",
            "country_code": "IN",
            "latitude": 10.3673,
            "longitude": 77.9803,
            "timezone": "Asia/Kolkata",
        },
    )
    assert prop.status_code == 201
    assert prop.json()["timezone"] == "Asia/Kolkata"

    listing = client.post(
        f"/v1/me/properties/{prop.json()['id']}/listings",
        headers=host_headers,
        json={"title": "Inventory parking", "parking_type": "open_lot"},
    )
    assert listing.status_code == 201
    listing_id = listing.json()["id"]
    assert (
        client.post(f"/v1/me/listings/{listing_id}/submit", headers=host_headers).status_code == 200
    )
    assert (
        client.post(
            f"/v1/admin/listings/{listing_id}/approve",
            headers=admin_headers,
            json={"reason": "test approval"},
        ).status_code
        == 200
    )
    assert (
        client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers).status_code
        == 200
    )
    return listing_id


def test_availability_hold_idempotency_release_and_ownership() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host_headers = _headers("inventory-host")
    traveller_headers = _headers("inventory-traveller")
    other_traveller_headers = _headers("inventory-other-traveller")
    other_host_headers = _headers("inventory-other-host")

    with TestClient(app) as client:
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        assert (
            client.post("/v1/me/roles", headers=host_headers, json={"role": "host"}).status_code
            == 200
        )
        listing_id = _published_listing(client, host_headers)

        inventory = client.post(
            f"/v1/me/listings/{listing_id}/inventory",
            headers=host_headers,
            json={"label": "Bay A"},
        )
        assert inventory.status_code == 201
        inventory_id = inventory.json()["id"]

        future = datetime.now(timezone.utc) + timedelta(days=2)
        local_weekday = future.astimezone(ZoneInfo("Asia/Kolkata")).weekday()
        rules = client.put(
            f"/v1/me/inventory/{inventory_id}/availability",
            headers=host_headers,
            json={
                "rules": [
                    {"weekday": local_weekday, "start_local": "00:00:00", "end_local": "00:00:00"}
                ]
            },
        )
        assert rules.status_code == 204

        starts_at = future.replace(hour=15, minute=0, second=0, microsecond=0)
        ends_at = starts_at + timedelta(hours=3)
        availability = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params={"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        assert availability.status_code == 200
        assert availability.json() == [{"inventory_unit_id": inventory_id, "available": True}]

        assert client.post("/v1/me/bootstrap", headers=traveller_headers).status_code == 200
        hold_payload = {
            "inventory_unit_id": inventory_id,
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        }
        hold = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "inventory-hold-0001"},
            json=hold_payload,
        )
        assert hold.status_code == 201
        hold_id = hold.json()["id"]

        replay = client.post(
            "/v1/me/holds",
            headers={**traveller_headers, "X-Idempotency-Key": "inventory-hold-0001"},
            json=hold_payload,
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == hold_id

        assert client.post("/v1/me/bootstrap", headers=other_traveller_headers).status_code == 200
        conflict = client.post(
            "/v1/me/holds",
            headers={**other_traveller_headers, "X-Idempotency-Key": "inventory-hold-0002"},
            json=hold_payload,
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "INVENTORY_UNAVAILABLE"

        assert (
            client.delete(f"/v1/me/holds/{hold_id}", headers=other_traveller_headers).status_code
            == 404
        )
        assert (
            client.delete(f"/v1/me/holds/{hold_id}", headers=traveller_headers).status_code == 204
        )

        second = client.post(
            "/v1/me/holds",
            headers={**other_traveller_headers, "X-Idempotency-Key": "inventory-hold-0003"},
            json=hold_payload,
        )
        assert second.status_code == 201
        assert (
            client.delete(
                f"/v1/me/holds/{second.json()['id']}", headers=other_traveller_headers
            ).status_code
            == 204
        )

        assert client.post("/v1/me/bootstrap", headers=other_host_headers).status_code == 200
        assert (
            client.post(
                "/v1/me/roles", headers=other_host_headers, json={"role": "host"}
            ).status_code
            == 200
        )
        hidden = client.put(
            f"/v1/me/inventory/{inventory_id}/availability",
            headers=other_host_headers,
            json={"rules": []},
        )
        assert hidden.status_code == 404

        blackout = client.post(
            f"/v1/me/inventory/{inventory_id}/exceptions",
            headers=host_headers,
            json={
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
                "is_available": False,
                "reason": "maintenance",
            },
        )
        assert blackout.status_code == 201
        unavailable = client.get(
            f"/v1/search/parking/{listing_id}/availability",
            params={"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        assert unavailable.status_code == 200
        assert unavailable.json()[0]["available"] is False


def test_database_exclusion_constraint_allows_exactly_one_overlapping_active_hold() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host_headers = _headers("inventory-race-host")
    traveller_headers = _headers("inventory-race-traveller")

    with TestClient(app) as client:
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        assert (
            client.post("/v1/me/roles", headers=host_headers, json={"role": "host"}).status_code
            == 200
        )
        listing_id = _published_listing(client, host_headers)
        inventory = client.post(
            f"/v1/me/listings/{listing_id}/inventory",
            headers=host_headers,
            json={"label": "Race Bay"},
        )
        assert inventory.status_code == 201
        inventory_id = inventory.json()["id"]
        traveller = client.post("/v1/me/bootstrap", headers=traveller_headers)
        assert traveller.status_code == 200
        user_id = traveller.json()["id"]

    starts_at = datetime.now(timezone.utc) + timedelta(days=3)
    ends_at = starts_at + timedelta(hours=2)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    def attempt(index: int) -> bool:
        try:
            with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO inventory_holds "
                    "(id, inventory_unit_id, user_id, starts_at, ends_at, expires_at, status, idempotency_key) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'active', %s)",
                    (
                        uuid4(),
                        inventory_id,
                        user_id,
                        starts_at,
                        ends_at,
                        expires_at,
                        f"race-{index}-{uuid4()}",
                    ),
                )
            return True
        except psycopg.Error:
            return False

    with ThreadPoolExecutor(max_workers=20) as executor:
        outcomes = list(executor.map(attempt, range(50)))
    assert sum(outcomes) == 1
