from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.journeys.fake import FakeRoutingProvider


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
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def test_corridor_cost_fee_evidence_and_economic_expansion_gate() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        admin_headers = _headers("m19-admin")
        admin = client.post("/v1/me/bootstrap", headers=admin_headers)
        assert admin.status_code == 200
        admin_id = admin.json()["id"]
        _grant_role(admin_id, "admin")

        created = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": f"m19-{uuid4().hex[:8]}",
                "version": 1,
                "name": "M19 Unit Economics Corridor",
                "acquisition_cohort": "controlled-unit-economics",
                "min_latitude": 10.0,
                "min_longitude": 75.0,
                "max_latitude": 11.0,
                "max_longitude": 76.0,
            },
        )
        assert created.status_code == 201
        corridor_id = created.json()["id"]

        now = datetime.now(UTC).isoformat()
        cost_payload = {
            "resource_type": "parking",
            "cost_type": "support",
            "currency": "INR",
            "amount_minor": 750,
            "support_minutes": 15,
            "evidence_ref": "ops://m19/support-case-1",
            "note": "Concierge support during controlled pilot.",
            "occurred_at": now,
        }
        cost = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/cost-events",
            headers={**admin_headers, "X-Idempotency-Key": "m19-cost-support-0001"},
            json=cost_payload,
        )
        assert cost.status_code == 201
        assert cost.json()["amount_minor"] == 750

        duplicate = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/cost-events",
            headers={**admin_headers, "X-Idempotency-Key": "m19-cost-support-0001"},
            json=cost_payload,
        )
        assert duplicate.status_code == 201
        assert duplicate.json()["id"] == cost.json()["id"]

        conflict = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/cost-events",
            headers={**admin_headers, "X-Idempotency-Key": "m19-cost-support-0001"},
            json={**cost_payload, "amount_minor": 751},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        reversal = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/cost-events",
            headers={**admin_headers, "X-Idempotency-Key": "m19-cost-reversal-0001"},
            json={
                **cost_payload,
                "direction": "reversal",
                "reverses_event_id": cost.json()["id"],
                "evidence_ref": "ops://m19/support-case-1-correction",
                "note": "Correction of the original cost entry.",
            },
        )
        assert reversal.status_code == 201
        assert reversal.json()["direction"] == "reversal"

        experiment = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/experiments",
            headers=admin_headers,
            json={
                "resource_type": "parking",
                "name": "Parking fee acceptance",
                "method": "host_interview",
                "hypothesis": "Hosts will accept a transparent category-specific platform fee.",
                "target_persona": "independent parking hosts",
            },
        )
        assert experiment.status_code == 201
        experiment_id = experiment.json()["id"]
        started = client.post(
            f"/v1/admin/economics/experiments/{experiment_id}/start",
            headers=admin_headers,
        )
        assert started.status_code == 200
        assert started.json()["state"] == "running"

        observation = client.post(
            f"/v1/admin/economics/experiments/{experiment_id}/observations",
            headers={**admin_headers, "X-Idempotency-Key": "m19-fee-observation-0001"},
            json={
                "audience": "host",
                "response": "accept",
                "currency": "INR",
                "quoted_order_value_minor": 10000,
                "quoted_traveller_fee_bps": 0,
                "quoted_supplier_fee_bps": 500,
                "evidence_ref": "interview://m19/host-1",
                "note": "Accepted when payout protection and support were explained.",
                "observed_at": now,
            },
        )
        assert observation.status_code == 201

        snapshot = client.post(
            f"/v1/admin/economics/corridors/{corridor_id}/snapshots",
            headers=admin_headers,
            json={
                "resource_type": "parking",
                "currency": "INR",
                "window_days": 14,
                "cost_capture_complete": True,
                "cost_capture_evidence_ref": "ops://m19/cost-ledger-reviewed",
            },
        )
        assert snapshot.status_code == 201
        economics = snapshot.json()
        assert len(economics["evidence_sha256"]) == 64
        assert economics["economics_ready"] is False
        assert "insufficient_economic_booking_volume" in economics["blockers"]
        assert economics["support_cost_minor"] == 0
        assert economics["support_minutes"] == 0

        evidence_id = str(uuid4())
        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO pilot_evidence_snapshots (
                    id,corridor_id,window_days,published_parking,published_stays,corridor_searches,
                    corridor_zero_results,search_success_rate,confirmed_bookings,cancelled_bookings,
                    cancellation_rate,critical_open_cases,invited_participants,active_participants,
                    completed_participants,withdrawn_participants,min_published_supply,
                    min_stage_gate_searches,min_search_success_rate,min_confirmed_bookings,
                    max_critical_open_cases,min_active_participants,min_completed_participants,
                    max_cancellation_rate,expansion_ready,blockers,evidence_sha256,created_by_user_id
                ) VALUES (
                    %s,%s,14,5,0,20,0,1.0,5,0,0.0,0,5,5,3,0,5,20,0.7,5,0,5,3,0.2,
                    true,'{}',%s,%s
                )
                """,
                (evidence_id, corridor_id, "a" * 64, admin_id),
            )
            connection.commit()

        no_economics = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/decisions",
            headers=admin_headers,
            json={
                "evidence_snapshot_id": evidence_id,
                "decision": "expand",
                "rationale": "Expansion must also require a passing unit-economics snapshot.",
            },
        )
        assert no_economics.status_code == 409
        assert no_economics.json()["error"]["code"] == "PILOT_ECONOMIC_EVIDENCE_REQUIRED"

        blocked_economics = client.post(
            f"/v1/admin/evidence/corridors/{corridor_id}/decisions",
            headers=admin_headers,
            json={
                "evidence_snapshot_id": evidence_id,
                "economic_snapshot_id": economics["id"],
                "decision": "expand",
                "rationale": "A failing economic gate must prevent corridor expansion.",
            },
        )
        assert blocked_economics.status_code == 409
        assert blocked_economics.json()["error"]["code"] == "PILOT_ECONOMIC_GATE_NOT_MET"
