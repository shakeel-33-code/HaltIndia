from __future__ import annotations

import os

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator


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


def _grant_role(user_id: str, role: str) -> None:
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO user_roles (user_id,role) "
            "VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def test_route_service_moderation_freshness_and_observations() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    contributor = _headers("m10-contributor")
    moderator = _headers("m10-moderator")
    traveller = _headers("m10-traveller")

    with TestClient(app) as client:
        contributor_user = client.post(
            "/v1/me/bootstrap",
            headers=contributor,
        ).json()
        moderator_user = client.post(
            "/v1/me/bootstrap",
            headers=moderator,
        ).json()
        assert client.post(
            "/v1/me/bootstrap",
            headers=traveller,
        ).status_code == 200
        _grant_role(contributor_user["id"], "contributor")
        _grant_role(moderator_user["id"], "moderator")

        forbidden = client.post(
            "/v1/me/route-services",
            headers=traveller,
            json={
                "category": "water",
                "name": "Untrusted Water",
                "latitude": 18.5204,
                "longitude": 73.8567,
                "city": "Pune",
                "region": "Maharashtra",
                "country_code": "IN",
                "source_type": "community",
                "verification_method": "community_confirmed",
                "water": {"potable": True, "refill_method": "tap"},
            },
        )
        assert forbidden.status_code == 403

        created = client.post(
            "/v1/me/route-services",
            headers=contributor,
            json={
                "category": "water",
                "name": "Pune Traveller Water Point",
                "description": "Public refill tap near the highway.",
                "latitude": 18.5204,
                "longitude": 73.8567,
                "city": "Pune",
                "region": "Maharashtra",
                "country_code": "in",
                "source_type": "community",
                "verification_method": "community_confirmed",
                "water": {
                    "potable": True,
                    "refill_method": "tap",
                    "vehicle_accessible": True,
                },
            },
        )
        assert created.status_code == 201
        service_id = created.json()["id"]
        assert created.json()["moderation_state"] == "pending"
        assert created.json()["freshness_state"] == "unverified"

        hidden = client.get(
            "/v1/search/services/nearby?lat=18.5204&lon=73.8567&radius_km=2"
        )
        assert hidden.status_code == 200
        assert hidden.json()["items"] == []

        queue = client.get(
            "/v1/admin/route-services/review-queue",
            headers=moderator,
        )
        assert queue.status_code == 200
        assert any(item["id"] == service_id for item in queue.json())

        approved = client.post(
            f"/v1/admin/route-services/{service_id}/review",
            headers=moderator,
            json={"approve": True},
        )
        assert approved.status_code == 200
        assert approved.json()["moderation_state"] == "approved"
        assert approved.json()["freshness_state"] == "fresh"
        assert approved.json()["confidence_level"] == "medium"

        visible = client.get(
            "/v1/search/services/nearby"
            "?lat=18.5204&lon=73.8567&radius_km=2&category=water"
        )
        assert visible.status_code == 200
        assert [item["id"] for item in visible.json()["items"]] == [service_id]
        assert visible.json()["items"][0]["country_code"] == "IN"
        assert visible.json()["items"][0]["water"]["potable"] is True
        assert "created_by_user_id" not in visible.json()["items"][0]
        assert "reviewed_by_user_id" not in visible.json()["items"][0]

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE route_services "
                "SET freshness_expires_at=now()-interval '1 second' "
                "WHERE id=%s",
                (service_id,),
            )
            connection.commit()

        fresh_only = client.get(
            "/v1/search/services/nearby?lat=18.5204&lon=73.8567&radius_km=2"
        )
        assert fresh_only.json()["items"] == []
        stale_allowed = client.get(
            "/v1/search/services/nearby"
            "?lat=18.5204&lon=73.8567&radius_km=2&fresh_only=false"
        )
        assert stale_allowed.status_code == 200
        assert stale_allowed.json()["items"][0]["freshness_state"] == "stale"

        observation_headers = {
            **contributor,
            "X-Idempotency-Key": "m10-confirm-water-1",
        }
        observation = client.post(
            f"/v1/me/route-services/{service_id}/observations",
            headers=observation_headers,
            json={
                "observation_type": "confirm_open",
                "note": "Confirmed today.",
            },
        )
        assert observation.status_code == 201
        observation_id = observation.json()["id"]

        repeated = client.post(
            f"/v1/me/route-services/{service_id}/observations",
            headers=observation_headers,
            json={
                "observation_type": "confirm_open",
                "note": "Confirmed today.",
            },
        )
        assert repeated.status_code == 201
        assert repeated.json()["id"] == observation_id
        assert repeated.json()["state"] == "pending"

        accepted = client.post(
            f"/v1/admin/route-services/observations/{observation_id}/review",
            headers=moderator,
            json={"accept": True},
        )
        assert accepted.status_code == 200
        assert accepted.json()["state"] == "accepted"

        replay_after_review = client.post(
            f"/v1/me/route-services/{service_id}/observations",
            headers=observation_headers,
            json={
                "observation_type": "confirm_open",
                "note": "Confirmed today.",
            },
        )
        assert replay_after_review.status_code == 201
        assert replay_after_review.json() == {
            "id": observation_id,
            "state": "accepted",
        }

        refreshed = client.get(
            "/v1/search/services/nearby?lat=18.5204&lon=73.8567&radius_km=2"
        )
        assert refreshed.status_code == 200
        assert refreshed.json()["items"][0]["freshness_state"] == "fresh"


def test_wrong_typed_details_are_rejected() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    contributor = _headers("m10-details-contributor")
    with TestClient(app) as client:
        user = client.post("/v1/me/bootstrap", headers=contributor).json()
        _grant_role(user["id"], "contributor")
        response = client.post(
            "/v1/me/route-services",
            headers=contributor,
            json={
                "category": "fuel",
                "name": "Wrong typed service",
                "latitude": 12.97,
                "longitude": 77.59,
                "city": "Bengaluru",
                "region": "Karnataka",
                "country_code": "IN",
                "source_type": "community",
                "verification_method": "community_confirmed",
                "water": {"potable": False, "refill_method": "tap"},
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "ROUTE_SERVICE_DETAILS_INVALID"
