from __future__ import annotations

import os
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.journeys.fake import FakeRoutingProvider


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


def test_corridor_requires_complete_activation_attestations_and_attributes_events() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        admin_headers, admin_id = _bootstrap(client, "m16-admin")
        _grant_role(admin_id, "admin")

        created = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": f"test-corridor-{uuid4().hex[:8]}",
                "version": 1,
                "name": "M16 Test Corridor",
                "acquisition_cohort": "concierge-road-travellers",
                "min_latitude": 12.0,
                "min_longitude": 77.0,
                "max_latitude": 13.0,
                "max_longitude": 78.0,
            },
        )
        assert created.status_code == 201
        corridor_id = created.json()["id"]

        incomplete = client.post(
            f"/v1/admin/activation/corridors/{corridor_id}/activate",
            headers=admin_headers,
        )
        assert incomplete.status_code == 409

        attestations = client.get(
            f"/v1/admin/activation/corridors/{corridor_id}/attestations",
            headers=admin_headers,
        )
        assert attestations.status_code == 200
        assert len(attestations.json()) == 6
        for item in attestations.json():
            approved = client.put(
                f"/v1/admin/activation/corridors/{corridor_id}/attestations/{item['kind']}",
                headers=admin_headers,
                json={
                    "state": "approved",
                    "evidence_ref": f"runbook://m16/{item['kind']}/reviewed",
                },
            )
            assert approved.status_code == 200

        activated = client.post(
            f"/v1/admin/activation/corridors/{corridor_id}/activate",
            headers=admin_headers,
        )
        assert activated.status_code == 200
        assert activated.json()["state"] == "active"

        status = client.get("/v1/activation/status")
        assert status.status_code == 200
        assert status.json()["active"] is True
        assert status.json()["corridor"]["id"] == corridor_id
        assert status.json()["missing_attestations"] == []

        session_id = str(uuid4())
        event = client.post(
            "/v1/pilot/events",
            json={
                "anonymous_session_id": session_id,
                "event_type": "corridor_search_completed",
                "outcome": "results",
            },
        )
        assert event.status_code == 202
        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT corridor_id FROM pilot_events WHERE anonymous_session_id=%s",
                (session_id,),
            )
            assert str(cursor.fetchone()[0]) == corridor_id

        gates = client.get(
            f"/v1/admin/activation/corridors/{corridor_id}/stage-gates?window_days=14",
            headers=admin_headers,
        )
        assert gates.status_code == 200
        assert gates.json()["corridor_searches"] >= 1
        assert isinstance(gates.json()["blockers"], list)

        paused = client.post(
            f"/v1/admin/activation/corridors/{corridor_id}/pause",
            headers=admin_headers,
        )
        assert paused.status_code == 200
        assert paused.json()["state"] == "paused"
        assert client.get("/v1/activation/status").json()["active"] is False
