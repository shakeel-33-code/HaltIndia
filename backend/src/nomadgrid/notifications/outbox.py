from __future__ import annotations

import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def enqueue_outbox_event(
    session: AsyncSession,
    *,
    event_type: str,
    aggregate_type: str,
    aggregate_id: UUID,
    recipient_user_id: UUID,
    payload: dict[str, object] | None = None,
) -> None:
    await session.execute(
        text(
            "INSERT INTO outbox_events "
            "(id, event_type, aggregate_type, aggregate_id, recipient_user_id, payload) "
            "VALUES (:id, :event_type, :aggregate_type, :aggregate_id, :recipient_user_id, "
            "CAST(:payload AS jsonb)) "
            "ON CONFLICT (event_type, aggregate_id, recipient_user_id) DO NOTHING"
        ),
        {
            "id": uuid4(),
            "event_type": event_type,
            "aggregate_type": aggregate_type,
            "aggregate_id": aggregate_id,
            "recipient_user_id": recipient_user_id,
            "payload": json.dumps(payload or {}),
        },
    )
