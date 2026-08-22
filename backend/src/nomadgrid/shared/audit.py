from __future__ import annotations

import json
from collections.abc import Mapping
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def append_audit_record(
    session: AsyncSession,
    *,
    actor_user_id: UUID | None,
    subject_user_id: UUID | None,
    action: str,
    target_type: str,
    target_id: UUID | None,
    metadata: Mapping[str, object] | None = None,
) -> None:
    """Append a security/domain audit record without sensitive payload content."""
    await session.execute(
        text(
            "INSERT INTO audit_records "
            "(id, actor_user_id, subject_user_id, action, target_type, target_id, metadata) "
            "VALUES (:id, :actor_user_id, :subject_user_id, :action, :target_type, "
            ":target_id, CAST(:metadata AS jsonb))"
        ),
        {
            "id": uuid4(),
            "actor_user_id": actor_user_id,
            "subject_user_id": subject_user_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "metadata": json.dumps(metadata or {}, separators=(",", ":")),
        },
    )
