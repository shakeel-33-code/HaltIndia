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


def test_launch_readiness_separates_technical_configuration_from_field_proof() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        admin, admin_id = _bootstrap(client, "m27-admin")
        traveller, _ = _bootstrap(client, "m27-traveller")
        _grant_role(admin_id, "admin")

        capabilities = client.get("/v1/launch/capabilities", headers=traveller)
        assert capabilities.status_code == 200
        assert "real completed bookings and support cases" in capabilities.json()["proof_required"]

        corridor = client.post(
            "/v1/admin/activation/corridors",
            headers=admin,
            json={
                "code": "m27-readiness",
                "version": 1,
                "name": "M27 Readiness Corridor",
                "acquisition_cohort": "launch-control",
                "min_latitude": 20.0,
                "min_longitude": 75.0,
                "max_latitude": 21.0,
                "max_longitude": 76.0,
            },
        )
        assert corridor.status_code == 201
        corridor_id = corridor.json()["id"]

        unauthorized = client.get("/v1/admin/launch/readiness", headers=traveller)
        assert unauthorized.status_code == 403

        readiness = client.get("/v1/admin/launch/readiness", headers=admin)
        assert readiness.status_code == 200
        item = next(row for row in readiness.json()["corridors"] if row["corridor_id"] == corridor_id)
        assert item["technically_configured"] is False
        assert item["field_validated_for_expansion"] is False
        assert "activation_attestations_incomplete" in item["blockers"]
        assert "operational_evidence_missing" in item["blockers"]
        assert "economic_evidence_missing" in item["blockers"]
        assert "expansion_decision_missing" in item["blockers"]
