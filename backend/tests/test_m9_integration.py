from __future__ import annotations

import io
import os

import psycopg
from fastapi.testclient import TestClient
from PIL import Image

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.media.local import LocalObjectStorageProvider
from nomadgrid.media.worker import process_media_jobs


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


def _image_bytes() -> bytes:
    image = Image.new("RGB", (900, 600), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    image.close()
    return buffer.getvalue()


def _approved_listing(client: TestClient, *, suffix: str) -> tuple[dict[str, str], str, str]:
    host_headers = _headers(f"m9-host-{suffix}", f"m9-host-{suffix}@example.test")
    admin_headers = _headers(f"m9-admin-{suffix}", f"m9-admin-{suffix}@example.test")
    host = client.post("/v1/me/bootstrap", headers=host_headers)
    assert host.status_code == 200
    assert (
        client.post("/v1/me/roles", headers=host_headers, json={"role": "host"}).status_code == 200
    )
    admin = client.post("/v1/me/bootstrap", headers=admin_headers)
    assert admin.status_code == 200
    _grant_role(admin.json()["id"], "admin")

    prop = client.post(
        "/v1/me/properties",
        headers=host_headers,
        json={
            "name": f"M9 property {suffix}",
            "property_type": "residential",
            "address_line1": "1 Trust Road",
            "city": "Pune",
            "region": "Maharashtra",
            "country_code": "IN",
            "latitude": 18.5204,
            "longitude": 73.8567,
            "timezone": "Asia/Kolkata",
        },
    )
    assert prop.status_code == 201
    property_id = prop.json()["id"]
    listing = client.post(
        f"/v1/me/properties/{property_id}/listings",
        headers=host_headers,
        json={
            "title": f"M9 parking {suffix}",
            "parking_type": "open_lot",
            "max_height_cm": 350,
            "max_width_cm": 300,
            "max_length_cm": 800,
            "max_weight_kg": 6000,
            "gate_width_cm": 320,
            "lighting": True,
            "access_24h": True,
        },
    )
    assert listing.status_code == 201
    listing_id = listing.json()["id"]
    assert (
        client.post(f"/v1/me/listings/{listing_id}/submit", headers=host_headers).status_code == 200
    )
    approved = client.post(
        f"/v1/admin/listings/{listing_id}/approve",
        headers=admin_headers,
        json={"reason": "approved for M9 test"},
    )
    assert approved.status_code == 200
    assert (
        client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers).status_code
        == 200
    )
    return host_headers, property_id, listing_id


def test_material_property_change_invalidates_public_supply_and_requires_rereview() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        host_headers, property_id, listing_id = _approved_listing(client, suffix="property-change")
        assert client.get(f"/v1/search/parking/{listing_id}").status_code == 200

        changed = client.patch(
            f"/v1/me/properties/{property_id}",
            headers=host_headers,
            json={"address_line1": "99 Changed Trust Road"},
        )
        assert changed.status_code == 200
        assert client.get(f"/v1/search/parking/{listing_id}").status_code == 404

        owned = client.get(f"/v1/me/listings/{listing_id}", headers=host_headers)
        assert owned.status_code == 200
        assert owned.json()["state"] == "paused"
        assert owned.json()["verification_state"] == "unverified"
        assert owned.json()["approved_revision"] < owned.json()["verification_revision"]

        publish = client.post(f"/v1/me/listings/{listing_id}/publish", headers=host_headers)
        assert publish.status_code == 409
        assert publish.json()["error"]["code"] == "LISTING_REVERIFICATION_REQUIRED"


def test_sanitized_media_becomes_ready_and_invalidates_prior_approval() -> None:
    provider = LocalObjectStorageProvider()
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        object_storage_provider=provider,
    )
    with TestClient(app) as client:
        host_headers, _property_id, listing_id = _approved_listing(client, suffix="media")
        image = _image_bytes()
        upload = client.post(
            f"/v1/me/listings/{listing_id}/media/uploads",
            headers=host_headers,
            json={
                "mime_type": "image/jpeg",
                "size_bytes": len(image),
                "purpose": "listing_photo",
                "sort_order": 0,
            },
        )
        assert upload.status_code == 201
        upload_body = upload.json()
        put = client.put(
            upload_body["upload_url"],
            headers=upload_body["upload_headers"],
            content=image,
        )
        assert put.status_code == 204
        complete = client.post(
            f"/v1/me/listings/{listing_id}/media/{upload_body['id']}/complete",
            headers=host_headers,
        )
        assert complete.status_code == 200
        assert complete.json()["state"] == "processing"

        assert process_media_jobs(provider) == 1
        media = client.get(f"/v1/me/listings/{listing_id}/media", headers=host_headers)
        assert media.status_code == 200
        assert media.json()[0]["state"] == "ready"
        assert media.json()[0]["width_px"] == 900
        assert media.json()[0]["height_px"] == 600

        listing = client.get(f"/v1/me/listings/{listing_id}", headers=host_headers)
        assert listing.json()["state"] == "paused"
        assert listing.json()["verification_state"] == "unverified"
        assert client.get(f"/v1/search/parking/{listing_id}/media").json() == []
