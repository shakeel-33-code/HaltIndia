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


def test_real_corridor_cohort_evidence_and_decision_are_auditable() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        admin_headers, admin_id = _bootstrap(client, "m17-admin")
        traveller_headers, traveller_id = _bootstrap(client, "m17-traveller")
        _grant_role(admin_id, "admin")

        created = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": f"m17-{uuid4().hex[:8]}",
                "version": 1,
                "name": "M17 Evidence Corridor",
                "acquisition_cohort": "controlled-concierge-cohort",
                "min_latitude": 11.0,
                "min_longitude": 76.0,
                "max_latitude": 12.0,
                "max_longitude": 77.0,
            },
        )
        assert created.status_code == 201
        corridor_id = created.json()["id"]

        attestations = client.get(
            f"/v1/admin/activation/corridors/{corridor_id}/attestations",
            headers=admin_headers,
        )
        assert attestations.status_code == 200
        for item in attestations.json():
            approved = client.put(
                f"/v1/admin/activation/corridors/{corridor_id}/attestations/{item['kind']}",
                headers=admin_headers,
                json={
                    "state": "approved",
                    "evidence_ref": f"runbook://m17/{item['kind']}/reviewed",
                },
            )
            assert approved.status_code == 200
        activated = client.post(
            f"/v1/admin/activation/corridors/{corridor_id}/activate",
            headers=admin_headers,
        )
        assert activated.status_code == 200

        invited = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/participants",
            headers=admin_headers,
            json={
                "user_id": traveller_id,
                "cohort_label": "week-1-road-travellers",
                "terms_version": "pilot-v1",
            },
        )
        assert invited.status_code == 201
        assert invited.json()["state"] == "invited"

        accepted = client.post(
            f"/v1/me/evidence/corridors/{corridor_id}/participation/accept",
            headers=traveller_headers,
        )
        assert accepted.status_code == 200
        assert accepted.json()["state"] == "active"

        case = client.post(
            "/v1/me/pilot/cases",
            headers=traveller_headers,
            json={
                "case_type": "support",
                "severity": "medium",
                "summary": "Traveller needs concierge help during the controlled pilot.",
            },
        )
        assert case.status_code == 201
        case_id = case.json()["id"]
        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute("SELECT corridor_id FROM pilot_cases WHERE id=%s", (case_id,))
            assert str(cursor.fetchone()[0]) == corridor_id

        completed = client.post(
            f"/v1/admin/evidence/participants/{invited.json()['id']}/complete",
            headers=admin_headers,
        )
        assert completed.status_code == 200
        assert completed.json()["state"] == "completed"

        snapshot = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/snapshots?window_days=14",
            headers=admin_headers,
        )
        assert snapshot.status_code == 201
        body = snapshot.json()
        assert body["completed_participants"] >= 1
        assert len(body["evidence_sha256"]) == 64
        assert body["expansion_ready"] is False
        assert "published_supply_below_threshold" in body["blockers"]

        rejected = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/decisions",
            headers=admin_headers,
            json={
                "evidence_snapshot_id": body["id"],
                "decision": "expand",
                "rationale": "This should not be accepted while the evidence gate has blockers.",
            },
        )
        assert rejected.status_code == 409
        assert rejected.json()["error"]["code"] == "PILOT_EXPANSION_GATE_NOT_MET"

        continued = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/decisions",
            headers=admin_headers,
            json={
                "evidence_snapshot_id": body["id"],
                "decision": "continue",
                "rationale": (
                    "Continue concierge operations while collecting supply and booking evidence."
                ),
            },
        )
        assert continued.status_code == 201
        assert continued.json()["decision"] == "continue"

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            try:
                cursor.execute(
                    "UPDATE pilot_evidence_snapshots SET expansion_ready=true WHERE id=%s",
                    (body["id"],),
                )
            except psycopg.errors.RaiseException:
                connection.rollback()
            else:
                raise AssertionError("evidence snapshot mutation must be rejected")

        paused = client.post(
            f"/v1/admin/activation/corridors/{corridor_id}/pause",
            headers=admin_headers,
        )
        assert paused.status_code == 200
