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


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def _seed_corridor_evidence() -> tuple[str, str]:
    service_id = str(uuid4())
    alert_id = str(uuid4())
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT id FROM users ORDER BY created_at LIMIT 1")
        user_id = cursor.fetchone()[0]
        now = datetime.now(UTC)
        cursor.execute(
            """
            INSERT INTO route_services
              (id,created_by_user_id,reviewed_by_user_id,category,name,location,city,region,
               country_code,moderation_state,operational_state,seasonal_state,source_type,
               verification_method,last_verified_at,freshness_expires_at,confidence_level,
               confidence_reason,reviewed_at)
            VALUES
              (%s,%s,%s,'fuel','M14 Corridor Fuel',
               ST_SetSRID(ST_MakePoint(77.60,12.98),4326)::geography,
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
            INSERT INTO safety_alerts
              (id,reporter_user_id,category,severity,title,description,location,starts_at,expires_at,
               moderation_state,confidence_level,reviewed_at,reviewed_by_user_id)
            VALUES
              (%s,%s,'hazard','medium','M14 Corridor Hazard','Moderated route hazard for M14.',
               ST_SetSRID(ST_MakePoint(77.61,12.99),4326)::geography,%s,%s,
               'approved','medium',%s,%s)
            """,
            (alert_id, user_id, now - timedelta(minutes=5), now + timedelta(hours=4), now, user_id),
        )
        connection.commit()
    return service_id, alert_id


def test_trip_ownership_reroute_and_corridor_intelligence() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        owner, _owner_id = _bootstrap(client, "m14-trip-owner")
        stranger, _ = _bootstrap(client, "m14-trip-stranger")
        service_id, alert_id = _seed_corridor_evidence()

        created = client.post(
            "/v1/me/journeys/trips",
            headers=owner,
            json={
                "name": "Bengaluru corridor",
                "origin": {"latitude": 12.95, "longitude": 77.55},
                "destination": {"latitude": 13.05, "longitude": 77.70},
                "waypoints": [
                    {"latitude": 12.99, "longitude": 77.61, "label": "Corridor waypoint"}
                ],
            },
        )
        assert created.status_code == 201
        trip_id = created.json()["id"]
        assert created.json()["routing_provider"] == "fake"
        assert created.json()["route_revision"] == 1
        assert created.json()["route_distance_m"] > 0

        isolated = client.get(f"/v1/me/journeys/trips/{trip_id}", headers=stranger)
        assert isolated.status_code == 404

        corridor = client.get(
            f"/v1/me/journeys/trips/{trip_id}/corridor",
            headers=owner,
            params={"max_detour_m": 5000, "resource_types": "route_service,safety_alert"},
        )
        assert corridor.status_code == 200
        ids = {item["resource_id"] for item in corridor.json()["items"]}
        assert service_id in ids
        assert alert_id in ids
        assert all(item["explanation"] for item in corridor.json()["items"])

        rerouted = client.post(f"/v1/me/journeys/trips/{trip_id}/reroute", headers=owner)
        assert rerouted.status_code == 200
        assert rerouted.json()["route_revision"] == 2


def test_route_correction_is_idempotent_and_moderated() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        traveller, _ = _bootstrap(client, "m14-correction-reporter")
        moderator, moderator_id = _bootstrap(client, "m14-correction-moderator")
        _grant_role(moderator_id, "moderator")
        body = {
            "category": "low_clearance",
            "location": {"latitude": 12.99, "longitude": 77.61},
            "note": "Bridge clearance appears unsafe for tall camper vehicles.",
            "max_height_cm": 280,
        }
        headers = {**traveller, "X-Idempotency-Key": "m14-correction-001"}
        created = client.post("/v1/me/journeys/route-corrections", headers=headers, json=body)
        assert created.status_code == 201
        correction_id = created.json()["id"]
        assert created.json()["moderation_state"] == "pending"

        replay = client.post("/v1/me/journeys/route-corrections", headers=headers, json=body)
        assert replay.status_code == 201
        assert replay.json()["id"] == correction_id

        blocked = client.get("/v1/admin/journeys/route-corrections/review-queue", headers=traveller)
        assert blocked.status_code == 403
        queue = client.get("/v1/admin/journeys/route-corrections/review-queue", headers=moderator)
        assert queue.status_code == 200
        assert any(item["id"] == correction_id for item in queue.json())

        reviewed = client.post(
            f"/v1/admin/journeys/route-corrections/{correction_id}/review",
            headers=moderator,
            json={"state": "approved", "resolution_note": "Confirmed as route-access evidence."},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["moderation_state"] == "approved"


def test_offline_pack_is_owner_scoped_and_revision_bound() -> None:
    app = create_app(
        DevelopmentHeaderAuthenticator(),
        routing_provider=FakeRoutingProvider(),
    )
    with TestClient(app) as client:
        owner, _ = _bootstrap(client, "m14-offline-owner")
        other, _ = _bootstrap(client, "m14-offline-other")
        created = client.post(
            "/v1/me/journeys/trips",
            headers=owner,
            json={
                "name": "Offline route",
                "origin": {"latitude": 12.90, "longitude": 77.50},
                "destination": {"latitude": 13.10, "longitude": 77.75},
            },
        )
        assert created.status_code == 201
        trip_id = created.json()["id"]

        forbidden = client.post(f"/v1/me/journeys/trips/{trip_id}/offline-pack", headers=other)
        assert forbidden.status_code == 404

        pack = client.post(f"/v1/me/journeys/trips/{trip_id}/offline-pack", headers=owner)
        assert pack.status_code == 200
        assert pack.json()["trip_id"] == trip_id
        assert pack.json()["route_revision"] == 1
        assert pack.json()["snapshot"]["trip"]["id"] == trip_id

        replay = client.post(f"/v1/me/journeys/trips/{trip_id}/offline-pack", headers=owner)
        assert replay.status_code == 200
        assert replay.json()["id"] == pack.json()["id"]
