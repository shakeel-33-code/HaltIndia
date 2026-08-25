from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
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
    user = client.post("/v1/me/bootstrap", headers=headers)
    assert user.status_code == 200
    profile = client.patch(
        "/v1/me/profile",
        headers=headers,
        json={"display_name": subject.replace("-", " ").title()},
    )
    assert profile.status_code == 200
    return headers, user.json()["id"]


def _seed_route_evidence(user_id: str) -> tuple[str, str]:
    service_id = str(uuid4())
    correction_id = str(uuid4())
    now = datetime.now(UTC)
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO route_services
              (id,created_by_user_id,reviewed_by_user_id,category,name,location,city,region,
               country_code,moderation_state,operational_state,seasonal_state,source_type,
               verification_method,last_verified_at,freshness_expires_at,confidence_level,
               confidence_reason,reviewed_at)
            VALUES
              (%s,%s,%s,'fuel','M21 Routed Fuel',
               ST_SetSRID(ST_MakePoint(77.611,12.991),4326)::geography,
               'Bengaluru','Karnataka','IN','approved','open','year_round','nomadgrid_staff',
               'staff_checked',%s,%s,'high','authoritative_recent_verification',%s)
            """,
            (service_id, user_id, user_id, now, now + timedelta(days=7), now),
        )
        cursor.execute(
            """
            INSERT INTO road_service_details
              (route_service_id,service_kind,twenty_four_hours,roadside_assistance,fuel_types)
            VALUES (%s,'fuel',true,false,'petrol,diesel')
            """,
            (service_id,),
        )
        cursor.execute(
            """
            INSERT INTO route_corrections
              (id,reporter_user_id,category,location,note,max_height_cm,moderation_state,
               idempotency_key,reviewed_by_user_id,reviewed_at)
            VALUES
              (%s,%s,'low_clearance',
               ST_SetSRID(ST_MakePoint(77.61,12.99),4326)::geography,
               'Verified low bridge near the selected traveller route.',280,'approved',
               'm21-seeded-correction',%s,%s)
            """,
            (correction_id, user_id, user_id, now),
        )
        connection.commit()
    return service_id, correction_id


def test_routed_detour_advisories_and_enriched_offline_pack() -> None:
    provider = FakeRoutingProvider()
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=provider,
    )
    with TestClient(app) as client:
        headers, user_id = _bootstrap(client, "m21-route-owner")
        service_id, correction_id = _seed_route_evidence(user_id)
        created = client.post(
            "/v1/me/journeys/trips",
            headers=headers,
            json={
                "name": "M21 Bengaluru route",
                "origin": {"latitude": 12.95, "longitude": 77.55},
                "destination": {"latitude": 13.05, "longitude": 77.70},
                "waypoints": [
                    {"latitude": 12.99, "longitude": 77.61, "label": "Route anchor"}
                ],
            },
        )
        assert created.status_code == 201
        trip_id = created.json()["id"]

        detours = client.get(
            f"/v1/me/journeys/trips/{trip_id}/detour-corridor",
            headers=headers,
            params={"max_detour_m": 5000, "resource_types": "route_service"},
        )
        assert detours.status_code == 200
        item = next(
            item for item in detours.json()["items"] if item["resource_id"] == service_id
        )
        assert item["route_distance_m"] > 0
        assert any("routed access detour" in line for line in item["explanation"])
        assert any("estimated detour time" in line for line in item["explanation"])

        advisories = client.get(
            f"/v1/me/journeys/trips/{trip_id}/route-advisories",
            headers=headers,
        )
        assert advisories.status_code == 200
        assert advisories.json()["vehicle_constraints_applied_by_provider"] is False
        assert any(
            item["correction_id"] == correction_id for item in advisories.json()["advisories"]
        )

        refreshed = client.post(
            f"/v1/me/journeys/trips/{trip_id}/offline-pack/refresh",
            headers=headers,
        )
        assert refreshed.status_code == 200
        snapshot = refreshed.json()["snapshot"]
        assert snapshot["route_geometry"]["type"] == "LineString"
        assert snapshot["vehicle_constraints_applied_by_provider"] is False
        assert any(
            item["correction_id"] == correction_id for item in snapshot["route_advisories"]
        )

        latest = client.get(
            f"/v1/me/journeys/trips/{trip_id}/offline-pack/latest",
            headers=headers,
        )
        assert latest.status_code == 200
        assert latest.json()["id"] == refreshed.json()["id"]
        assert latest.json()["route_revision"] == created.json()["route_revision"]
