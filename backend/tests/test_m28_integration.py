from __future__ import annotations

import os
from uuid import uuid4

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


def _grant_admin(user_id: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,'admin') ON CONFLICT DO NOTHING",
            (user_id,),
        )
        connection.commit()


def _create_active_corridor(admin_id: str) -> str:
    corridor_id = str(uuid4())
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO pilot_corridors "
            "(id,code,version,name,acquisition_cohort,state,min_latitude,min_longitude,max_latitude,max_longitude,created_by_user_id,activated_by_user_id,activated_at) "
            "VALUES (%s,%s,1,'M28 Field Corridor','road-trip-car','active',10.0,70.0,11.0,71.0,%s,%s,now())",
            (corridor_id, f"m28-{uuid4().hex[:8]}", admin_id, admin_id),
        )
        connection.commit()
    return corridor_id


def test_field_pilot_plan_evidence_and_readiness_gate() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        admin, admin_id = _bootstrap(client, "m28-admin")
        _grant_admin(admin_id)
        traveller, traveller_id = _bootstrap(client, "m28-traveller")
        del traveller
        corridor_id = _create_active_corridor(admin_id)

        plan = client.post(
            f"/v1/admin/field-pilot/corridors/{corridor_id}/plans",
            headers=admin,
            json={
                "version": 1,
                "primary_resource_type": "parking",
                "primary_persona": "car road trip",
                "acquisition_channel": "road-trip club",
                "hypothesis": "Verified route-fit parking can clear a supervised booking in this corridor.",
                "required_zones": ["north"],
                "min_host_interviews": 1,
                "min_traveller_interviews": 1,
                "min_verified_supply": 1,
                "min_supply_per_zone": 1,
                "min_fallback_per_zone": 0,
                "min_active_participants": 1,
                "min_completed_concierge_sessions": 1,
                "min_completed_bookings": 1,
            },
        )
        assert plan.status_code == 201
        plan_id = plan.json()["id"]

        readiness = client.get(f"/v1/admin/field-pilot/plans/{plan_id}/readiness", headers=admin)
        assert readiness.status_code == 200
        assert readiness.json()["readiness_met"] is False
        assert "host_interviews_below_target" in readiness.json()["blockers"]
        assert "verified_supply_below_target" in readiness.json()["blockers"]

        for audience in ("host", "traveller"):
            interview = client.post(
                f"/v1/admin/field-pilot/plans/{plan_id}/interviews",
                headers=admin,
                json={
                    "audience": audience,
                    "topic": "booking",
                    "persona": "car road trip",
                    "summary": "Observed real booking objection and recorded the supervised pilot evidence.",
                    "objections": ["arrival confidence"],
                    "evidence_ref": f"field-interview/{audience}/001",
                    "observed_at": "2026-08-26T00:00:00Z",
                },
            )
            assert interview.status_code == 201

        approval = client.post(
            f"/v1/admin/field-pilot/plans/{plan_id}/approve",
            headers=admin,
            json={"evidence_ref": "field-plan/review/001"},
        )
        assert approval.status_code == 200
        started = client.post(f"/v1/admin/field-pilot/plans/{plan_id}/start", headers=admin)
        assert started.status_code == 200
        assert started.json()["state"] == "running"

        participant_id = str(uuid4())
        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO pilot_participants (id,corridor_id,user_id,state,cohort_label,terms_version,invited_by_user_id,accepted_at) "
                "VALUES (%s,%s,%s,'active','m28','v1',%s,now())",
                (participant_id, corridor_id, traveller_id, admin_id),
            )
            connection.commit()

        concierge = client.post(
            f"/v1/admin/field-pilot/plans/{plan_id}/sessions",
            headers=admin,
            json={"participant_id": participant_id, "idempotency_key": "m28-session-001"},
        )
        assert concierge.status_code == 201
        session_id = concierge.json()["id"]
        complete_without_booking = client.patch(
            f"/v1/admin/field-pilot/sessions/{session_id}",
            headers=admin,
            json={"state": "completed", "evidence_ref": "concierge/001"},
        )
        assert complete_without_booking.status_code == 200

        final_readiness = client.get(f"/v1/admin/field-pilot/plans/{plan_id}/readiness", headers=admin)
        assert final_readiness.status_code == 200
        body = final_readiness.json()
        assert body["host_interviews"] == 1
        assert body["traveller_interviews"] == 1
        assert body["active_participants"] == 1
        assert body["completed_concierge_sessions"] == 1
        assert body["readiness_met"] is False
        assert "verified_supply_below_target" in body["blockers"]
        assert "completed_bookings_below_target" in body["blockers"]
