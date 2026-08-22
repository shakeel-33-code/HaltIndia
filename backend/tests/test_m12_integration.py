from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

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
            "INSERT INTO user_roles (user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )
        connection.commit()


def _bootstrap_profile(
    client: TestClient, subject: str, display_name: str
) -> tuple[dict[str, str], str]:
    headers = _headers(subject)
    user = client.post("/v1/me/bootstrap", headers=headers)
    assert user.status_code == 200
    profile = client.patch(
        "/v1/me/profile",
        headers=headers,
        json={"display_name": display_name},
    )
    assert profile.status_code == 200
    return headers, user.json()["id"]


def test_task_oriented_communities_and_membership_moderation() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        owner, _owner_id = _bootstrap_profile(client, "m12-community-owner", "Route Host")
        member, member_id = _bootstrap_profile(client, "m12-community-member", "Route Traveller")

        created = client.post(
            "/v1/me/community/communities",
            headers=owner,
            json={
                "name": "Western Ghats Road Intelligence",
                "slug": "western-ghats-road-intelligence",
                "description": (
                    "Route conditions, verified facilities and practical destination advice."
                ),
                "scope_type": "route",
                "visibility": "public",
                "latitude": 15.2993,
                "longitude": 74.124,
                "radius_km": 80,
            },
        )
        assert created.status_code == 201
        community_id = created.json()["id"]
        assert created.json()["member_count"] == 1

        blocked_before_join = client.post(
            f"/v1/me/community/communities/{community_id}/threads",
            headers=member,
            json={
                "kind": "destination_advice",
                "title": "Roadside stop advice",
                "body": "Which verified stop is best before the pass?",
            },
        )
        assert blocked_before_join.status_code == 403

        joined = client.post(
            f"/v1/me/community/communities/{community_id}/join",
            headers=member,
        )
        assert joined.status_code == 204

        thread = client.post(
            f"/v1/me/community/communities/{community_id}/threads",
            headers=member,
            json={
                "kind": "destination_advice",
                "title": "Roadside stop advice",
                "body": "Which verified stop is best before the pass?",
            },
        )
        assert thread.status_code == 201
        assert thread.json()["author_display_name"] == "Route Traveller"
        thread_id = thread.json()["id"]

        public_threads = client.get(f"/v1/community/communities/{community_id}/threads")
        assert public_threads.status_code == 200
        assert [item["id"] for item in public_threads.json()] == [thread_id]

        banned = client.patch(
            f"/v1/me/community/communities/{community_id}/members/{member_id}",
            headers=owner,
            json={"state": "banned"},
        )
        assert banned.status_code == 204
        cannot_post = client.post(
            f"/v1/me/community/communities/{community_id}/threads",
            headers=member,
            json={
                "kind": "meetup",
                "title": "Meet at the verified fuel stop",
                "body": "Anyone crossing tomorrow morning?",
            },
        )
        assert cannot_post.status_code == 403

        private = client.post(
            "/v1/me/community/communities",
            headers=owner,
            json={
                "name": "Private convoy",
                "slug": "private-convoy-m12",
                "scope_type": "trip",
                "visibility": "private",
            },
        )
        assert private.status_code == 201
        private_id = private.json()["id"]
        assert (
            client.post(
                f"/v1/me/community/communities/{private_id}/join",
                headers=member,
            ).status_code
            == 403
        )
        invited = client.post(
            f"/v1/me/community/communities/{private_id}/members/{member_id}",
            headers=owner,
            json={"role": "member"},
        )
        assert invited.status_code == 204
        private_post = client.post(
            f"/v1/me/community/communities/{private_id}/threads",
            headers=member,
            json={
                "kind": "meetup",
                "title": "Convoy departure",
                "body": "Departure is coordinated inside this private group.",
            },
        )
        assert private_post.status_code == 201
        assert client.get(f"/v1/community/communities/{private_id}").status_code == 404


def test_verified_direct_messages_are_private_idempotent_and_blockable() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        first, first_id = _bootstrap_profile(client, "m12-dm-first", "First Traveller")
        second, second_id = _bootstrap_profile(client, "m12-dm-second", "Second Traveller")
        third, _third_id = _bootstrap_profile(client, "m12-dm-third", "Third Traveller")

        conversation = client.post(
            f"/v1/me/community/direct-conversations/{second_id}",
            headers=first,
        )
        assert conversation.status_code == 201
        conversation_id = conversation.json()["id"]
        assert conversation.json()["other_user_id"] == second_id

        assert (
            client.get(
                f"/v1/me/community/direct-conversations/{conversation_id}/messages",
                headers=third,
            ).status_code
            == 404
        )

        message_headers = {**first, "X-Idempotency-Key": "m12-direct-message-0001"}
        sent = client.post(
            f"/v1/me/community/direct-conversations/{conversation_id}/messages",
            headers=message_headers,
            json={"body": "Meet at the verified public fuel stop, not at a private address."},
        )
        assert sent.status_code == 201
        message_id = sent.json()["id"]
        replay = client.post(
            f"/v1/me/community/direct-conversations/{conversation_id}/messages",
            headers=message_headers,
            json={"body": "Meet at the verified public fuel stop, not at a private address."},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == message_id

        inbox = client.get("/v1/me/community/direct-conversations", headers=second)
        assert inbox.status_code == 200
        assert inbox.json()[0]["unread_count"] == 1

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT payload::text FROM outbox_events "
                "WHERE event_type='direct_message.created' AND aggregate_id=%s",
                (message_id,),
            )
            payload = cursor.fetchone()[0]
            assert "verified public fuel stop" not in payload
            assert "conversation_id" in payload

        assert (
            client.post(
                f"/v1/me/community/blocks/{first_id}",
                headers=second,
            ).status_code
            == 204
        )
        blocked = client.post(
            f"/v1/me/community/direct-conversations/{conversation_id}/messages",
            headers={**first, "X-Idempotency-Key": "m12-direct-message-0002"},
            json={"body": "This message must be blocked."},
        )
        assert blocked.status_code == 403


def test_safety_alerts_require_moderation_and_expire() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        reporter, _reporter_id = _bootstrap_profile(client, "m12-alert-reporter", "Alert Reporter")
        observer, _observer_id = _bootstrap_profile(client, "m12-alert-observer", "Alert Observer")
        moderator, moderator_id = _bootstrap_profile(
            client, "m12-alert-moderator", "Safety Moderator"
        )
        _grant_role(moderator_id, "moderator")

        expires_at = datetime.now(UTC) + timedelta(hours=8)
        created = client.post(
            "/v1/me/community/safety-alerts",
            headers=reporter,
            json={
                "category": "road_closed",
                "severity": "high",
                "title": "Pass temporarily closed",
                "description": (
                    "Road closure reported near the pass; awaiting moderator validation."
                ),
                "latitude": 15.32,
                "longitude": 74.12,
                "route_context": "NH corridor test",
                "expires_at": expires_at.isoformat(),
            },
        )
        assert created.status_code == 201
        alert_id = created.json()["id"]
        assert created.json()["moderation_state"] == "pending"

        hidden = client.get("/v1/community/safety-alerts/nearby?lat=15.32&lon=74.12&radius_km=5")
        assert hidden.status_code == 200
        assert hidden.json() == []

        forbidden = client.post(
            f"/v1/admin/community/safety-alerts/{alert_id}/review",
            headers=observer,
            json={"approve": True, "confidence_level": "medium"},
        )
        assert forbidden.status_code == 403

        queue = client.get(
            "/v1/admin/community/safety-alerts/review-queue",
            headers=moderator,
        )
        assert queue.status_code == 200
        assert any(item["id"] == alert_id for item in queue.json())

        approved = client.post(
            f"/v1/admin/community/safety-alerts/{alert_id}/review",
            headers=moderator,
            json={"approve": True, "confidence_level": "low"},
        )
        assert approved.status_code == 200
        assert approved.json()["moderation_state"] == "approved"

        visible = client.get("/v1/community/safety-alerts/nearby?lat=15.32&lon=74.12&radius_km=5")
        assert visible.status_code == 200
        assert [item["id"] for item in visible.json()] == [alert_id]
        assert "reporter_user_id" not in visible.json()[0]

        observation = client.post(
            f"/v1/me/community/safety-alerts/{alert_id}/observations",
            headers={**observer, "X-Idempotency-Key": "m12-alert-observation-01"},
            json={
                "observation_type": "confirm",
                "note": "Confirmed from the public approach road.",
            },
        )
        assert observation.status_code == 201
        observation_id = observation.json()["id"]
        accepted = client.post(
            f"/v1/admin/community/safety-alert-observations/{observation_id}/review",
            headers=moderator,
            json={"accept": True},
        )
        assert accepted.status_code == 200

        refreshed_queue = client.get(
            "/v1/community/safety-alerts/nearby?lat=15.32&lon=74.12&radius_km=5"
        )
        assert refreshed_queue.json()[0]["confidence_level"] == "medium"

        resolved = client.post(
            f"/v1/me/community/safety-alerts/{alert_id}/observations",
            headers={**reporter, "X-Idempotency-Key": "m12-alert-resolved-01"},
            json={"observation_type": "resolved", "note": "Road reopened."},
        )
        assert resolved.status_code == 201
        resolved_id = resolved.json()["id"]
        assert (
            client.post(
                f"/v1/admin/community/safety-alert-observations/{resolved_id}/review",
                headers=moderator,
                json={"accept": True},
            ).status_code
            == 200
        )
        no_longer_visible = client.get(
            "/v1/community/safety-alerts/nearby?lat=15.32&lon=74.12&radius_km=5"
        )
        assert no_longer_visible.json() == []

        report = client.post(
            "/v1/me/community/reports",
            headers=observer,
            json={
                "target_type": "safety_alert",
                "target_id": alert_id,
                "reason": "misinformation",
                "details": "Test moderation report.",
            },
        )
        assert report.status_code == 201
        reports = client.get("/v1/admin/community/reports", headers=moderator)
        assert reports.status_code == 200
        assert any(item["id"] == report.json()["id"] for item in reports.json())
