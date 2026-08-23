from __future__ import annotations

import os
from uuid import uuid4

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
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def _insert_passing_source_evidence(
    *,
    corridor_id: str,
    admin_id: str,
) -> tuple[str, str]:
    operational_id = str(uuid4())
    economic_id = str(uuid4())
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO pilot_evidence_snapshots (
                id,corridor_id,window_days,published_parking,published_stays,
                corridor_searches,corridor_zero_results,search_success_rate,
                confirmed_bookings,cancelled_bookings,cancellation_rate,
                critical_open_cases,invited_participants,active_participants,
                completed_participants,withdrawn_participants,min_published_supply,
                min_stage_gate_searches,min_search_success_rate,min_confirmed_bookings,
                max_critical_open_cases,min_active_participants,min_completed_participants,
                max_cancellation_rate,expansion_ready,blockers,evidence_sha256,
                created_by_user_id
            ) VALUES (
                %s,%s,14,10,0,50,5,0.90,12,1,0.0769,0,0,8,6,0,
                5,20,0.70,5,0,5,3,0.20,true,'{}',%s,%s
            )
            """,
            (operational_id, corridor_id, "a" * 64, admin_id),
        )
        cursor.execute(
            """
            INSERT INTO pilot_economic_snapshots (
                id,corridor_id,resource_type,currency,window_days,booking_count,
                gross_booking_value_minor,gross_collected_minor,
                realized_platform_revenue_minor,refunded_booking_count,refunded_minor,
                refund_rate,payment_processing_cost_minor,support_cost_minor,
                support_minutes,verification_cost_minor,host_acquisition_cost_minor,
                traveller_acquisition_cost_minor,refund_handling_cost_minor,fraud_cost_minor,
                chargeback_cost_minor,other_cost_minor,variable_cost_minor,
                contribution_margin_minor,contribution_margin_per_booking_minor,
                payment_cost_bps,support_minutes_per_booking,fee_observation_count,
                fee_acceptance_rate,min_economic_bookings,
                min_contribution_margin_per_booking_minor,max_payment_cost_bps,
                max_support_minutes_per_booking,max_refund_rate,min_fee_observations,
                cost_capture_complete,cost_capture_evidence_ref,economics_ready,
                blockers,evidence_sha256,created_by_user_id
            ) VALUES (
                %s,%s,'parking','INR',14,12,120000,130000,12000,1,5000,0.0833,
                3000,1500,120,1000,1000,500,200,0,0,300,7500,4500,375,
                230.77,10,8,0.75,5,0,500,30,0.20,5,true,
                'runbook://m20/source-cost-review',true,'{}',%s,%s
            )
            """,
            (economic_id, corridor_id, "b" * 64, admin_id),
        )
        connection.commit()
    return operational_id, economic_id


def test_regional_policy_versioning_and_gated_corridor_replication() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        admin_headers = _headers("m20-admin")
        admin = client.post("/v1/me/bootstrap", headers=admin_headers)
        assert admin.status_code == 200
        admin_id = admin.json()["id"]
        _grant_role(admin_id, "admin")

        jurisdiction = client.post(
            "/v1/admin/policy/jurisdictions",
            headers=admin_headers,
            json={
                "code": f"m20-region-{uuid4().hex[:8]}",
                "name": "M20 Reviewed Region",
                "country_code": "IN",
                "region_code": "TEST",
                "min_latitude": 10.0,
                "min_longitude": 70.0,
                "max_latitude": 20.0,
                "max_longitude": 80.0,
            },
        )
        assert jurisdiction.status_code == 201
        jurisdiction_id = jurisdiction.json()["id"]

        activated = client.post(
            f"/v1/admin/policy/jurisdictions/{jurisdiction_id}/activate",
            headers=admin_headers,
            json={
                "legal_review_ref": "legal-review://m20/jurisdiction-v1",
                "legal_owner_user_id": admin_id,
            },
        )
        assert activated.status_code == 200
        assert activated.json()["state"] == "active"

        first_pack = client.post(
            f"/v1/admin/policy/jurisdictions/{jurisdiction_id}/packs",
            headers=admin_headers,
            json={
                "resource_type": "parking",
                "version": 1,
                "launch_supported": False,
                "requires_license": False,
                "tax_bps": 0,
                "invoice_required": False,
                "requirements": {"reviewed": True},
            },
        )
        assert first_pack.status_code == 201
        first_pack_id = first_pack.json()["id"]
        approved_first = client.post(
            f"/v1/admin/policy/packs/{first_pack_id}/approve",
            headers=admin_headers,
            json={"legal_review_ref": "legal-review://m20/parking-v1"},
        )
        assert approved_first.status_code == 200

        unsupported = client.get(
            "/v1/policy/resolve?resource_type=parking&latitude=15&longitude=75"
        )
        assert unsupported.status_code == 200
        assert unsupported.json()["supported"] is False

        second_pack = client.post(
            f"/v1/admin/policy/jurisdictions/{jurisdiction_id}/packs",
            headers=admin_headers,
            json={
                "resource_type": "parking",
                "version": 2,
                "launch_supported": True,
                "requires_license": False,
                "tax_bps": 1800,
                "invoice_required": True,
                "requirements": {
                    "host_declaration": True,
                    "professional_review": "required-before-launch",
                },
            },
        )
        assert second_pack.status_code == 201
        second_pack_id = second_pack.json()["id"]
        approved_second = client.post(
            f"/v1/admin/policy/packs/{second_pack_id}/approve",
            headers=admin_headers,
            json={"legal_review_ref": "legal-review://m20/parking-v2"},
        )
        assert approved_second.status_code == 200

        resolved = client.get(
            "/v1/policy/resolve?resource_type=parking&latitude=15&longitude=75"
        )
        assert resolved.status_code == 200
        assert resolved.json()["supported"] is True
        assert resolved.json()["policy_version"] == 2
        assert resolved.json()["tax_bps"] == 1800
        assert resolved.json()["invoice_required"] is True

        packs = client.get(
            f"/v1/admin/policy/jurisdictions/{jurisdiction_id}/packs",
            headers=admin_headers,
        )
        assert packs.status_code == 200
        states = {item["version"]: item["state"] for item in packs.json()}
        assert states[1] == "retired"
        assert states[2] == "approved"

        source = client.post(
            "/v1/admin/activation/corridors",
            headers=admin_headers,
            json={
                "code": f"m20-source-{uuid4().hex[:8]}",
                "version": 1,
                "name": "M20 Proven Source Corridor",
                "acquisition_cohort": "proven-road-travellers",
                "min_latitude": 11.0,
                "min_longitude": 71.0,
                "max_latitude": 12.0,
                "max_longitude": 72.0,
            },
        )
        assert source.status_code == 201
        source_corridor_id = source.json()["id"]
        operational_id, economic_id = _insert_passing_source_evidence(
            corridor_id=source_corridor_id,
            admin_id=admin_id,
        )

        target_code = f"m20-target-{uuid4().hex[:8]}"
        plan = client.post(
            "/v1/admin/policy/expansions",
            headers=admin_headers,
            json={
                "source_corridor_id": source_corridor_id,
                "target_jurisdiction_id": jurisdiction_id,
                "target_code": target_code,
                "target_version": 1,
                "target_name": "M20 Replicated Corridor",
                "acquisition_cohort": "replicated-road-travellers",
                "min_latitude": 13.0,
                "min_longitude": 73.0,
                "max_latitude": 14.0,
                "max_longitude": 74.0,
                "required_resource_types": ["parking"],
                "operational_snapshot_id": operational_id,
                "economic_snapshot_id": economic_id,
                "compliance_review_ref": "legal-review://m20/target-corridor",
            },
        )
        assert plan.status_code == 201
        plan_id = plan.json()["id"]

        readiness = client.get(
            f"/v1/admin/policy/expansions/{plan_id}/readiness",
            headers=admin_headers,
        )
        assert readiness.status_code == 200
        assert readiness.json() == {"plan_id": plan_id, "ready": True, "blockers": []}

        approved = client.post(
            f"/v1/admin/policy/expansions/{plan_id}/approve",
            headers=admin_headers,
        )
        assert approved.status_code == 200
        assert approved.json()["state"] == "approved"

        materialized = client.post(
            f"/v1/admin/policy/expansions/{plan_id}/materialize",
            headers=admin_headers,
        )
        assert materialized.status_code == 200
        assert materialized.json()["state"] == "materialized"
        new_corridor_id = materialized.json()["materialized_corridor_id"]
        assert new_corridor_id is not None

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT state,code FROM pilot_corridors WHERE id=%s",
                (new_corridor_id,),
            )
            assert cursor.fetchone() == ("draft", target_code)
            cursor.execute(
                "SELECT count(*) FROM pilot_activation_attestations WHERE corridor_id=%s",
                (new_corridor_id,),
            )
            assert cursor.fetchone()[0] == 6
