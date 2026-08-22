from __future__ import annotations

import os
from uuid import UUID

import psycopg
from fastapi.testclient import TestClient

from nomadgrid.app import create_app
from nomadgrid.identity.auth import DevelopmentHeaderAuthenticator
from nomadgrid.notifications import worker
from test_booking_integration import _grant_role, _headers, _setup_bookable_inventory


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _confirmed_ended_booking(
    client: TestClient, scenario: str
) -> tuple[dict[str, str], dict[str, str], str, str]:
    (
        host_headers,
        traveller_headers,
        listing_id,
        inventory_id,
        vehicle_id,
        starts_at,
        ends_at,
    ) = _setup_bookable_inventory(client)
    hold = client.post(
        "/v1/me/holds",
        headers={**traveller_headers, "X-Idempotency-Key": f"m8-hold-{scenario}"},
        json={
            "inventory_unit_id": inventory_id,
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        },
    )
    assert hold.status_code == 201
    booking = client.post(
        "/v1/me/bookings",
        headers={**traveller_headers, "X-Idempotency-Key": f"m8-booking-{scenario}"},
        json={"hold_id": hold.json()["id"], "vehicle_id": vehicle_id},
    )
    assert booking.status_code == 201
    booking_id = booking.json()["id"]
    allocation_id = booking.json()["allocation_id"]
    with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "UPDATE inventory_allocations SET starts_at=now()-interval '2 days', "
            "ends_at=now()-interval '1 day' WHERE id=%s",
            (allocation_id,),
        )
        cursor.execute(
            "UPDATE bookings SET status='confirmed', confirmed_at=now(), "
            "updated_at=now() WHERE id=%s",
            (booking_id,),
        )
    return host_headers, traveller_headers, listing_id, booking_id


def test_booking_backed_reviews_and_moderation() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        host_headers, traveller_headers, listing_id, booking_id = _confirmed_ended_booking(
            client, "reviews"
        )
        listing_review = client.post(
            f"/v1/me/bookings/{booking_id}/review",
            headers=traveller_headers,
            json={"rating": 5, "body": "Safe overnight stop"},
        )
        assert listing_review.status_code == 201
        duplicate = client.post(
            f"/v1/me/bookings/{booking_id}/review",
            headers=traveller_headers,
            json={"rating": 4},
        )
        assert duplicate.status_code == 409

        host_review = client.post(
            f"/v1/me/host/bookings/{booking_id}/review",
            headers=host_headers,
            json={"rating": 5, "body": "Respectful traveller"},
        )
        assert host_review.status_code == 201

        public = client.get(f"/v1/search/parking/{listing_id}/reviews")
        assert public.status_code == 200
        assert [item["id"] for item in public.json()["items"]] == [listing_review.json()["id"]]
        assert "author_user_id" not in public.json()["items"][0]

        received = client.get("/v1/me/reviews/received", headers=traveller_headers)
        assert received.status_code == 200
        assert [item["id"] for item in received.json()["items"]] == [host_review.json()["id"]]

        moderator_headers = _headers("m8-moderator")
        moderator = client.post("/v1/me/bootstrap", headers=moderator_headers)
        assert moderator.status_code == 200
        _grant_role(moderator.json()["id"], "moderator")
        hidden = client.post(
            f"/v1/admin/reviews/{listing_review.json()['id']}/hide",
            headers=moderator_headers,
        )
        assert hidden.status_code == 204
        assert client.get(f"/v1/search/parking/{listing_id}/reviews").json()["items"] == []
        restored = client.post(
            f"/v1/admin/reviews/{listing_review.json()['id']}/restore",
            headers=moderator_headers,
        )
        assert restored.status_code == 204


def test_booking_chat_is_private_idempotent_and_rate_limited() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        host_headers, traveller_headers, _, booking_id = _confirmed_ended_booking(client, "chat")
        created = client.post(
            f"/v1/me/booking-conversations/{booking_id}/messages",
            headers={**traveller_headers, "X-Idempotency-Key": "m8-message-idempotent"},
            json={"body": "Gate code question"},
        )
        assert created.status_code == 201
        replay = client.post(
            f"/v1/me/booking-conversations/{booking_id}/messages",
            headers={**traveller_headers, "X-Idempotency-Key": "m8-message-idempotent"},
            json={"body": "Gate code question"},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == created.json()["id"]

        host_conversations = client.get("/v1/me/booking-conversations", headers=host_headers)
        assert host_conversations.status_code == 200
        assert host_conversations.json()["items"][0]["unread_count"] == 1
        assert (
            client.post(
                f"/v1/me/booking-conversations/{booking_id}/read", headers=host_headers
            ).status_code
            == 204
        )

        stranger_headers = _headers("m8-stranger")
        assert client.post("/v1/me/bootstrap", headers=stranger_headers).status_code == 200
        hidden = client.get(
            f"/v1/me/booking-conversations/{booking_id}/messages", headers=stranger_headers
        )
        assert hidden.status_code == 404

        for index in range(19):
            response = client.post(
                f"/v1/me/booking-conversations/{booking_id}/messages",
                headers={**traveller_headers, "X-Idempotency-Key": f"m8-message-{index:02d}"},
                json={"body": f"message {index}"},
            )
            assert response.status_code == 201
        limited = client.post(
            f"/v1/me/booking-conversations/{booking_id}/messages",
            headers={**traveller_headers, "X-Idempotency-Key": "m8-message-over-limit"},
            json={"body": "too many"},
        )
        assert limited.status_code == 429

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT payload::text FROM outbox_events WHERE event_type='message.created' "
                "AND aggregate_id=%s",
                (UUID(created.json()["id"]),),
            )
            payload = cursor.fetchone()[0]
            assert "Gate code question" not in payload

        with psycopg.connect(_database_url()) as connection, connection.cursor() as cursor:
            cursor.execute("UPDATE bookings SET status='cancelled' WHERE id=%s", (booking_id,))
        blocked = client.post(
            f"/v1/me/booking-conversations/{booking_id}/messages",
            headers={**host_headers, "X-Idempotency-Key": "m8-after-cancel"},
            json={"body": "after cancel"},
        )
        assert blocked.status_code == 409


def test_outbox_projection_is_idempotent_and_notifications_are_scoped() -> None:
    app = create_app(DevelopmentHeaderAuthenticator())
    with TestClient(app) as client:
        host_headers, traveller_headers, _, booking_id = _confirmed_ended_booking(client, "notify")
        message = client.post(
            f"/v1/me/booking-conversations/{booking_id}/messages",
            headers={**traveller_headers, "X-Idempotency-Key": "m8-notify-message"},
            json={"body": "private body must not enter notification"},
        )
        assert message.status_code == 201

        projected_first = worker.project_outbox_events()
        projected_second = worker.project_outbox_events()
        assert projected_first >= 1
        assert projected_second == 0
        assert worker.deliver_due_notifications() >= 1

        host_notifications = client.get("/v1/me/notifications", headers=host_headers)
        assert host_notifications.status_code == 200
        kinds = {item["kind"] for item in host_notifications.json()["items"]}
        assert "message.created" in kinds
        for item in host_notifications.json()["items"]:
            assert "private body" not in item["body"]

        unread = client.get("/v1/me/notifications/unread-count", headers=host_headers)
        assert unread.status_code == 200
        assert unread.json()["unread_count"] >= 1
        notification_id = host_notifications.json()["items"][0]["id"]
        assert (
            client.post(
                f"/v1/me/notifications/{notification_id}/read", headers=host_headers
            ).status_code
            == 204
        )

        traveller_notifications = client.get("/v1/me/notifications", headers=traveller_headers)
        assert traveller_notifications.status_code == 200
        assert any(
            item["kind"] == "booking.confirmed" for item in traveller_notifications.json()["items"]
        )

        stranger = _headers("m8-notification-stranger")
        assert client.post("/v1/me/bootstrap", headers=stranger).status_code == 200
        assert (
            client.post(
                f"/v1/me/notifications/{notification_id}/read", headers=stranger
            ).status_code
            == 404
        )
