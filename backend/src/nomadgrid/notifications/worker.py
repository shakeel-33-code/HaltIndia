from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from nomadgrid.notifications.provider import (
    FakeNotificationProvider,
    NotificationDeliveryRequest,
    NotificationProvider,
    NotificationProviderError,
)

MAX_DELIVERY_ATTEMPTS = 5
_FAKE_PROVIDER: FakeNotificationProvider | None = None


@dataclass(frozen=True)
class NotificationTemplate:
    title: str
    body: str
    resource_type: str


TEMPLATES: dict[str, NotificationTemplate] = {
    "booking.confirmed": NotificationTemplate(
        "Booking confirmed", "Your booking is confirmed.", "booking"
    ),
    "booking.cancelled": NotificationTemplate(
        "Booking cancelled", "A booking was cancelled.", "booking"
    ),
    "refund.processed": NotificationTemplate(
        "Refund processed", "A booking refund was processed.", "refund"
    ),
    "message.created": NotificationTemplate(
        "New booking message", "You have a new message about a booking.", "booking_message"
    ),
    "review.created": NotificationTemplate(
        "New review", "You received a new booking review.", "review"
    ),
}


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _provider() -> NotificationProvider:
    global _FAKE_PROVIDER
    if _FAKE_PROVIDER is None:
        _FAKE_PROVIDER = FakeNotificationProvider(
            fail_first_attempt=os.environ.get("FAKE_NOTIFICATION_FAIL_FIRST", "false").lower()
            == "true"
        )
    return _FAKE_PROVIDER


def project_outbox_events(batch_size: int = 100) -> int:
    projected = 0
    with psycopg.connect(_database_url(), row_factory=dict_row) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, event_type, aggregate_id, recipient_user_id, attempts FROM outbox_events "
                "WHERE status IN ('pending','failed') AND available_at<=now() AND attempts<%s "
                "ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT %s",
                (MAX_DELIVERY_ATTEMPTS, batch_size),
            )
            events = cursor.fetchall()
            for event in events:
                template = TEMPLATES.get(event["event_type"])
                if template is None:
                    cursor.execute(
                        "UPDATE outbox_events SET status='failed', attempts=attempts+1, "
                        "last_error_code='UNKNOWN_EVENT_TYPE', available_at=now()+interval '1 hour' "
                        "WHERE id=%s",
                        (event["id"],),
                    )
                    continue
                notification_id = uuid4()
                cursor.execute(
                    "INSERT INTO notifications "
                    "(id, user_id, outbox_event_id, kind, title, body, resource_type, resource_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (outbox_event_id) DO NOTHING RETURNING id",
                    (
                        notification_id,
                        event["recipient_user_id"],
                        event["id"],
                        event["event_type"],
                        template.title,
                        template.body,
                        template.resource_type,
                        event["aggregate_id"],
                    ),
                )
                inserted = cursor.fetchone()
                if inserted is not None:
                    cursor.execute(
                        "INSERT INTO notification_deliveries "
                        "(id, notification_id, channel, status) VALUES (%s,%s,'fake','pending') "
                        "ON CONFLICT (notification_id, channel) DO NOTHING",
                        (uuid4(), notification_id),
                    )
                cursor.execute(
                    "UPDATE outbox_events SET status='processed', attempts=attempts+1, "
                    "processed_at=now(), locked_at=NULL, last_error_code=NULL WHERE id=%s",
                    (event["id"],),
                )
                projected += 1
    return projected


def deliver_due_notifications(batch_size: int = 100) -> int:
    provider = _provider()
    delivered = 0
    now = datetime.now(UTC)
    with psycopg.connect(_database_url(), row_factory=dict_row) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT d.id, d.attempts, n.id AS notification_id, n.user_id, n.title, n.body "
                "FROM notification_deliveries d JOIN notifications n ON n.id=d.notification_id "
                "WHERE d.status IN ('pending','failed') AND d.next_attempt_at<=now() "
                "AND d.attempts<%s ORDER BY d.next_attempt_at, d.id "
                "FOR UPDATE SKIP LOCKED LIMIT %s",
                (MAX_DELIVERY_ATTEMPTS, batch_size),
            )
            rows = cursor.fetchall()
            for row in rows:
                try:
                    provider.send(
                        NotificationDeliveryRequest(
                            notification_id=str(row["notification_id"]),
                            recipient_user_id=str(row["user_id"]),
                            title=row["title"],
                            body=row["body"],
                        )
                    )
                except NotificationProviderError:
                    attempts = row["attempts"] + 1
                    delay = min(60, 2 ** min(attempts, 6))
                    cursor.execute(
                        "UPDATE notification_deliveries SET status='failed', attempts=%s, "
                        "next_attempt_at=%s, last_error_code='PROVIDER_FAILURE' WHERE id=%s",
                        (attempts, now + timedelta(minutes=delay), row["id"]),
                    )
                    continue
                cursor.execute(
                    "UPDATE notification_deliveries SET status='sent', attempts=attempts+1, "
                    "sent_at=now(), last_error_code=NULL WHERE id=%s",
                    (row["id"],),
                )
                delivered += 1
    return delivered


def run_notification_cycle() -> tuple[int, int]:
    return project_outbox_events(), deliver_due_notifications()
