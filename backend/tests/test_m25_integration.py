from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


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


def test_safety_contacts_emergency_directory_and_guardrails() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        traveller, _ = _bootstrap(client, "m25-traveller")
        admin, admin_id = _bootstrap(client, "m25-admin")
        _grant_role(admin_id, "admin")

        invalid_contact = client.post(
            "/v1/me/safety/trusted-contacts",
            headers=traveller,
            json={"name": "Nobody"},
        )
        assert invalid_contact.status_code == 422

        contact = client.post(
            "/v1/me/safety/trusted-contacts",
            headers=traveller,
            json={"name": "Trusted Person", "email": "trusted@example.test"},
        )
        assert contact.status_code == 201
        contact_id = contact.json()["id"]

        contacts = client.get("/v1/me/safety/trusted-contacts", headers=traveller)
        assert contacts.status_code == 200
        assert [item["id"] for item in contacts.json()] == [contact_id]

        no_context = client.post(
            "/v1/me/safety/incidents",
            headers=traveller,
            json={
                "category": "other",
                "severity": "medium",
                "summary": "No booking or trip context",
            },
        )
        assert no_context.status_code == 422
        assert no_context.json()["error"]["code"] == "INCIDENT_CONTEXT_REQUIRED"

        emergency = client.put(
            "/v1/admin/safety/emergency-contacts",
            headers=admin,
            json={
                "country_code": "IN",
                "region": "Karnataka",
                "service": "general",
                "contact_value": "112",
                "source_ref": "reviewed-government-directory:m25-test",
            },
        )
        assert emergency.status_code == 200

        directory = client.get(
            "/v1/safety/emergency-contacts?country_code=IN&region=Karnataka",
            headers=traveller,
        )
        assert directory.status_code == 200
        assert any(item["contact_value"] == "112" for item in directory.json())

        scan = client.post("/v1/admin/safety/scan-missed-checkins", headers=admin)
        assert scan.status_code == 200
        assert scan.json()["created_incidents"] == 0

        missing_share = client.get("/v1/safety/share/not-a-real-token")
        assert missing_share.status_code == 404

        deleted = client.delete(f"/v1/me/safety/trusted-contacts/{contact_id}", headers=traveller)
        assert deleted.status_code == 204
