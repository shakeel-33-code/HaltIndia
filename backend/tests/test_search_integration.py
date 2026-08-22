from __future__ import annotations

import os
from uuid import UUID

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _headers(subject: str, email: str) -> dict[str, str]:
    return {"X-Dev-Auth-Subject": subject, "X-Dev-Auth-Email": email}


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id, role) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )


def _create_published_listing(
    client: TestClient,
    host_headers: dict[str, str],
    admin_headers: dict[str, str],
    *,
    name: str,
    latitude: float,
    longitude: float,
) -> str:
    prop = client.post(
        "/v1/me/properties",
        headers=host_headers,
        json={
            "name": name,
            "property_type": "parking_facility",
            "address_line1": "Private exact address",
            "city": "Dindigul",
            "region": "Tamil Nadu",
            "country_code": "IN",
            "latitude": latitude,
            "longitude": longitude,
        },
    )
    assert prop.status_code == 201
    listing = client.post(
        f"/v1/me/properties/{prop.json()['id']}/listings",
        headers=host_headers,
        json={
            "title": name,
            "parking_type": "covered",
            "max_height_cm": 320,
            "max_width_cm": 260,
            "max_length_cm": 700,
            "max_weight_kg": 5000,
            "gate_width_cm": 250,
            "covered": True,
            "lighting": True,
            "access_24h": True,
        },
    )
    assert listing.status_code == 201
    listing_id = listing.json()["id"]
    submitted = client.post(f"/v1/me/listings/{listing_id}/submit", headers=host_headers)
    assert submitted.status_code == 200
    approved = client.post(
        f"/v1/admin/listings/{listing_id}/approve",
        headers=admin_headers,
        json={"reason": "Approved for search integration test"},
    )
    assert approved.status_code == 200
    published = client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers)
    assert published.status_code == 200
    return listing_id


def test_nearby_bounds_cursor_privacy_and_vehicle_compatibility() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host_headers = _headers("geo-host", "geo-host@example.test")
    admin_headers = _headers("geo-admin", "geo-admin@example.test")
    traveller_headers = _headers("geo-traveller", "geo-traveller@example.test")

    with TestClient(app) as client:
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        assert (
            client.post("/v1/me/roles", headers=host_headers, json={"role": "host"}).status_code
            == 200
        )

        admin = client.post("/v1/me/bootstrap", headers=admin_headers)
        assert admin.status_code == 200
        _grant_role(admin.json()["id"], "admin")

        first_id = _create_published_listing(
            client,
            host_headers,
            admin_headers,
            name="Near covered parking",
            latitude=10.3673,
            longitude=77.9803,
        )
        second_id = _create_published_listing(
            client,
            host_headers,
            admin_headers,
            name="Farther covered parking",
            latitude=10.4073,
            longitude=78.0103,
        )

        nearby = client.get(
            "/v1/search/parking/nearby",
            params={"lat": 10.3673, "lon": 77.9803, "radius_km": 20, "limit": 1},
        )
        assert nearby.status_code == 200
        first_page = nearby.json()
        assert len(first_page["items"]) == 1
        assert first_page["items"][0]["listing_id"] == first_id
        assert first_page["items"][0]["distance_m"] <= 1
        assert "address_line1" not in first_page["items"][0]
        assert first_page["next_cursor"] is not None

        next_page = client.get(
            "/v1/search/parking/nearby",
            params={
                "lat": 10.3673,
                "lon": 77.9803,
                "radius_km": 20,
                "limit": 1,
                "cursor": first_page["next_cursor"],
            },
        )
        assert next_page.status_code == 200
        assert next_page.json()["items"][0]["listing_id"] == second_id

        bounds = client.get(
            "/v1/search/parking/bounds",
            params={"south": 10.35, "west": 77.96, "north": 10.38, "east": 78.0},
        )
        assert bounds.status_code == 200
        assert [item["listing_id"] for item in bounds.json()["items"]] == [first_id]

        detail = client.get(f"/v1/search/parking/{first_id}")
        assert detail.status_code == 200
        assert detail.json()["max_height_cm"] == 320
        assert "address_line1" not in detail.json()

        traveller = client.post("/v1/me/bootstrap", headers=traveller_headers)
        assert traveller.status_code == 200
        vehicle = client.post(
            "/v1/me/vehicles",
            headers=traveller_headers,
            json={
                "kind": "campervan",
                "height_cm": 280,
                "width_cm": 220,
                "length_cm": 620,
                "weight_kg": 3500,
            },
        )
        assert vehicle.status_code == 201
        compatibility = client.get(
            f"/v1/me/vehicles/{vehicle.json()['id']}/compatibility/{first_id}",
            headers=traveller_headers,
        )
        assert compatibility.status_code == 200
        assert compatibility.json() == {"status": "compatible", "reasons": []}

        other_headers = _headers("geo-other", "geo-other@example.test")
        other = client.post("/v1/me/bootstrap", headers=other_headers)
        assert other.status_code == 200
        hidden_vehicle = client.get(
            f"/v1/me/vehicles/{vehicle.json()['id']}/compatibility/{first_id}",
            headers=other_headers,
        )
        assert hidden_vehicle.status_code == 404
        assert hidden_vehicle.json()["error"]["code"] == "VEHICLE_NOT_FOUND"

    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT indexdef FROM pg_indexes "
            "WHERE tablename='properties' AND indexname='ix_properties_location_gist'"
        )
        indexdef = cursor.fetchone()
        assert indexdef is not None
        assert "using gist (location)" in indexdef[0].lower()


def test_search_rejects_invalid_bounds_and_cursor() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        bounds = client.get(
            "/v1/search/parking/bounds",
            params={"south": 11, "west": 77, "north": 10, "east": 78},
        )
        assert bounds.status_code == 422
        assert bounds.json()["error"]["code"] == "SEARCH_BOUNDS_INVALID"

        cursor = client.get(
            "/v1/search/parking/nearby",
            params={"lat": 10.3, "lon": 78.0, "cursor": "not-a-valid-cursor"},
        )
        assert cursor.status_code == 400
        assert cursor.json()["error"]["code"] == "SEARCH_CURSOR_INVALID"


def test_unpublished_listing_is_not_publicly_discoverable() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host_headers = _headers("geo-draft-host", "draft@example.test")
    with TestClient(app) as client:
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        client.post("/v1/me/roles", headers=host_headers, json={"role": "host"})
        prop = client.post(
            "/v1/me/properties",
            headers=host_headers,
            json={
                "name": "Draft property",
                "property_type": "parking_facility",
                "address_line1": "1 Private Road",
                "city": "Dindigul",
                "region": "Tamil Nadu",
                "country_code": "IN",
                "latitude": 10.36,
                "longitude": 77.98,
            },
        )
        listing = client.post(
            f"/v1/me/properties/{prop.json()['id']}/listings",
            headers=host_headers,
            json={"title": "Draft only", "parking_type": "open_lot"},
        )
        assert listing.status_code == 201
        listing_id = UUID(listing.json()["id"])
        assert client.get(f"/v1/search/parking/{listing_id}").status_code == 404
