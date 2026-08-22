from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


def _headers(subject: str, email: str) -> dict[str, str]:
    return {"X-Dev-Auth-Subject": subject, "X-Dev-Auth-Email": email}


def _grant_role(user_id: str, role: str) -> None:
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(database_url) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id, role) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )


def test_property_parking_listing_review_publish_and_ownership() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    host_headers = _headers("supply-host", "host@example.test")
    other_headers = _headers("supply-other", "other@example.test")
    admin_headers = _headers("supply-admin", "admin@example.test")

    with TestClient(app) as client:
        host = client.post("/v1/me/bootstrap", headers=host_headers)
        assert host.status_code == 200
        role = client.post("/v1/me/roles", headers=host_headers, json={"role": "host"})
        assert role.status_code == 200

        prop = client.post(
            "/v1/me/properties",
            headers=host_headers,
            json={
                "name": "Highway Garden",
                "property_type": "residential",
                "address_line1": "12 Service Road",
                "city": "Dindigul",
                "region": "Tamil Nadu",
                "country_code": "IN",
                "latitude": 10.3673,
                "longitude": 77.9803,
            },
        )
        assert prop.status_code == 201
        property_id = prop.json()["id"]
        assert abs(prop.json()["latitude"] - 10.3673) < 0.0001

        listing = client.post(
            f"/v1/me/properties/{property_id}/listings",
            headers=host_headers,
            json={
                "title": "Covered campervan parking",
                "parking_type": "covered",
                "max_height_cm": 320,
                "max_width_cm": 260,
                "max_length_cm": 700,
                "max_weight_kg": 5000,
                "gate_width_cm": 300,
                "covered": True,
                "lighting": True,
                "access_24h": True,
            },
        )
        assert listing.status_code == 201
        listing_id = listing.json()["id"]
        assert listing.json()["state"] == "draft"
        assert listing.json()["verification_state"] == "unverified"
        assert listing.json()["verification_revision"] == 1

        legacy_media = client.post(
            f"/v1/me/listings/{listing_id}/media",
            headers=host_headers,
            json={
                "mime_type": "image/webp",
                "size_bytes": 120000,
                "purpose": "listing_photo",
                "sort_order": 0,
            },
        )
        assert legacy_media.status_code == 409
        assert legacy_media.json()["error"]["code"] == "MEDIA_UPLOAD_FLOW_REQUIRED"

        submitted = client.post(f"/v1/me/listings/{listing_id}/submit", headers=host_headers)
        assert submitted.status_code == 200
        assert submitted.json()["state"] == "submitted"
        assert submitted.json()["verification_state"] == "pending"

        cannot_publish = client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers)
        assert cannot_publish.status_code == 409
        assert cannot_publish.json()["error"]["code"] == "LISTING_STATE_CONFLICT"

        other = client.post("/v1/me/bootstrap", headers=other_headers)
        assert other.status_code == 200
        client.post("/v1/me/roles", headers=other_headers, json={"role": "host"})
        hidden = client.get(f"/v1/me/listings/{listing_id}", headers=other_headers)
        assert hidden.status_code == 404
        assert hidden.json()["error"]["code"] == "LISTING_NOT_FOUND"

        admin = client.post("/v1/me/bootstrap", headers=admin_headers)
        assert admin.status_code == 200
        _grant_role(admin.json()["id"], "admin")

        queue = client.get("/v1/admin/listings/review-queue", headers=admin_headers)
        assert queue.status_code == 200
        assert any(item["id"] == listing_id for item in queue.json())

        approved = client.post(
            f"/v1/admin/listings/{listing_id}/approve",
            headers=admin_headers,
            json={"reason": "Location and evidence accepted"},
        )
        assert approved.status_code == 200
        assert approved.json()["state"] == "approved"
        assert approved.json()["verification_state"] == "approved"
        assert approved.json()["approved_revision"] == approved.json()["verification_revision"]

        published = client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers)
        assert published.status_code == 200
        assert published.json()["state"] == "published"

        paused = client.post(f"/v1/me/listings/{listing_id}/pause", headers=host_headers)
        assert paused.status_code == 200
        assert paused.json()["state"] == "paused"


def test_non_host_cannot_create_property() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    headers = _headers("supply-traveller", "traveller@example.test")
    with TestClient(app) as client:
        assert client.post("/v1/me/bootstrap", headers=headers).status_code == 200
        response = client.post(
            "/v1/me/properties",
            headers=headers,
            json={
                "name": "No Host Property",
                "property_type": "residential",
                "address_line1": "1 Road",
                "city": "Dindigul",
                "region": "Tamil Nadu",
                "country_code": "IN",
                "latitude": 10.36,
                "longitude": 77.98,
            },
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "HOST_ROLE_REQUIRED"
