from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.pilot.types import (
    PilotBounds,
    PilotCaseCreate,
    PilotCaseResponse,
    PilotCaseState,
    PilotCaseUpdate,
    PilotConfigResponse,
    PilotEventCreate,
    PilotEventResponse,
    PilotMetricBucket,
    PilotMetricsResponse,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/pilot", tags=["pilot"])
me_router = APIRouter(prefix="/v1/me/pilot", tags=["pilot"])
admin_router = APIRouter(prefix="/v1/admin/pilot", tags=["admin-pilot"])

PilotStateQuery = Annotated[PilotCaseState | None, Query()]


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not ({UserRole.MODERATOR, UserRole.ADMIN} & set(current_user.roles)):
        raise ApiError(
            status_code=403,
            code="REVIEWER_ROLE_REQUIRED",
            message="Moderator or administrator role required.",
        )


def _pilot_config() -> PilotConfigResponse:
    settings = get_settings()
    values = (
        settings.pilot_corridor_code,
        settings.pilot_corridor_name,
        settings.pilot_min_latitude,
        settings.pilot_min_longitude,
        settings.pilot_max_latitude,
        settings.pilot_max_longitude,
    )
    configured = all(value is not None for value in values)
    bounds = None
    if configured:
        assert settings.pilot_min_latitude is not None
        assert settings.pilot_min_longitude is not None
        assert settings.pilot_max_latitude is not None
        assert settings.pilot_max_longitude is not None
        bounds = PilotBounds(
            min_latitude=settings.pilot_min_latitude,
            min_longitude=settings.pilot_min_longitude,
            max_latitude=settings.pilot_max_latitude,
            max_longitude=settings.pilot_max_longitude,
        )
    return PilotConfigResponse(
        enabled=settings.pilot_enabled,
        configured=configured,
        corridor_code=settings.pilot_corridor_code,
        corridor_name=settings.pilot_corridor_name,
        bounds=bounds,
        support_mode=settings.pilot_support_mode,
        stage=settings.pilot_stage,
    )


@public_router.get("/config", response_model=PilotConfigResponse, operation_id="getPilotConfig")
async def get_pilot_config() -> PilotConfigResponse:
    return _pilot_config()


@public_router.post(
    "/events",
    response_model=PilotEventResponse,
    status_code=202,
    operation_id="recordPilotEvent",
)
async def record_pilot_event(payload: PilotEventCreate, session: SessionDep) -> PilotEventResponse:
    event_id = uuid4()
    now = datetime.now(UTC)
    active_corridor = await session.execute(
        text("SELECT id FROM pilot_corridors WHERE state='active' LIMIT 1")
    )
    corridor_id = active_corridor.scalar_one_or_none()
    await session.execute(
        text(
            "INSERT INTO pilot_events "
            "(id,anonymous_session_id,corridor_id,event_type,screen,resource_type,"
            "resource_id,outcome,latency_ms,created_at) VALUES "
            "(:id,:session_id,:corridor_id,:event_type,:screen,:resource_type,"
            ":resource_id,:outcome,:latency_ms,:created_at)"
        ),
        {
            "id": event_id,
            "session_id": payload.anonymous_session_id,
            "corridor_id": corridor_id,
            "event_type": payload.event_type,
            "screen": payload.screen,
            "resource_type": payload.resource_type,
            "resource_id": payload.resource_id,
            "outcome": payload.outcome,
            "latency_ms": payload.latency_ms,
            "created_at": now,
        },
    )
    await session.commit()
    return PilotEventResponse(id=event_id, accepted_at=now)


async def _load_case(session: SessionDep, case_id: UUID) -> PilotCaseResponse:
    result = await session.execute(
        text(
            "SELECT id,case_type,severity,state,summary,resource_type,resource_id,resolution_note,"
            "opened_by_user_id,created_at,updated_at,resolved_at FROM pilot_cases WHERE id=:id"
        ),
        {"id": case_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404, code="PILOT_CASE_NOT_FOUND", message="Pilot case not found."
        )
    return PilotCaseResponse.model_validate(dict(row))


@me_router.post(
    "/cases",
    response_model=PilotCaseResponse,
    status_code=201,
    operation_id="createMyPilotCase",
)
async def create_pilot_case(
    payload: PilotCaseCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotCaseResponse:
    case_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO pilot_cases "
            "(id,opened_by_user_id,case_type,severity,resource_type,resource_id,summary) VALUES "
            "(:id,:uid,:case_type,:severity,:resource_type,:resource_id,:summary)"
        ),
        {
            "id": case_id,
            "uid": current_user.id,
            "case_type": payload.case_type,
            "severity": payload.severity,
            "resource_type": payload.resource_type,
            "resource_id": payload.resource_id,
            "summary": payload.summary,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.case_opened",
        target_type="pilot_case",
        target_id=case_id,
        metadata={"case_type": payload.case_type, "severity": payload.severity},
    )
    await session.commit()
    return await _load_case(session, case_id)


@admin_router.get(
    "/cases",
    response_model=list[PilotCaseResponse],
    operation_id="listPilotCases",
)
async def list_pilot_cases(
    session: SessionDep,
    current_user: CurrentUserDep,
    state: PilotStateQuery = None,
) -> list[PilotCaseResponse]:
    _require_reviewer(current_user)
    query = "SELECT id FROM pilot_cases"
    params: dict[str, object] = {}
    if state is not None:
        query += " WHERE state=:state"
        params["state"] = state
    query += " ORDER BY created_at DESC,id DESC LIMIT 200"
    result = await session.execute(text(query), params)
    return [await _load_case(session, row[0]) for row in result.all()]


@admin_router.patch(
    "/cases/{case_id}",
    response_model=PilotCaseResponse,
    operation_id="updatePilotCase",
)
async def update_pilot_case(
    case_id: UUID,
    payload: PilotCaseUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotCaseResponse:
    _require_reviewer(current_user)
    resolved = payload.state in {PilotCaseState.RESOLVED, PilotCaseState.DISMISSED}
    result = await session.execute(
        text(
            "UPDATE pilot_cases SET state=:state,resolution_note=:note,"
            "resolved_at=CASE WHEN :resolved THEN now() ELSE NULL END,updated_at=now() "
            "WHERE id=:id RETURNING id"
        ),
        {
            "id": case_id,
            "state": payload.state,
            "note": payload.resolution_note,
            "resolved": resolved,
        },
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404, code="PILOT_CASE_NOT_FOUND", message="Pilot case not found."
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.case_updated",
        target_type="pilot_case",
        target_id=case_id,
        metadata={"state": payload.state},
    )
    await session.commit()
    return await _load_case(session, case_id)


@admin_router.get("/metrics", response_model=PilotMetricsResponse, operation_id="getPilotMetrics")
async def get_pilot_metrics(
    session: SessionDep,
    current_user: CurrentUserDep,
    window_days: int = Query(default=14, ge=1, le=90),
) -> PilotMetricsResponse:
    _require_reviewer(current_user)
    since = datetime.now(UTC) - timedelta(days=window_days)
    result = await session.execute(
        text(
            "SELECT event_type,count(*)::int AS count FROM pilot_events "
            "WHERE created_at>=:since GROUP BY event_type ORDER BY event_type"
        ),
        {"since": since},
    )
    buckets = [
        PilotMetricBucket(key=row["event_type"], count=row["count"]) for row in result.mappings()
    ]
    counts = {bucket.key: bucket.count for bucket in buckets}
    sessions = await session.execute(
        text(
            "SELECT count(DISTINCT anonymous_session_id)::int FROM pilot_events "
            "WHERE created_at>=:since"
        ),
        {"since": since},
    )
    searches = counts.get("corridor_search_completed", 0)
    zero_result = await session.execute(
        text(
            "SELECT count(*)::int FROM pilot_events WHERE created_at>=:since "
            "AND event_type='corridor_search_completed' AND outcome='zero_results'"
        ),
        {"since": since},
    )
    zero_count = zero_result.scalar_one()
    cases = await session.execute(
        text(
            "SELECT count(*)::int AS open_cases,"
            "count(*) FILTER (WHERE severity='critical')::int AS critical_open_cases "
            "FROM pilot_cases WHERE state IN ('open','in_review')"
        )
    )
    case_counts = cases.mappings().one()
    return PilotMetricsResponse(
        window_days=window_days,
        unique_sessions=sessions.scalar_one(),
        total_events=sum(counts.values()),
        event_counts=buckets,
        corridor_searches=searches,
        corridor_zero_results=zero_count,
        search_success_rate=(
            None if searches == 0 else round((searches - zero_count) / searches, 4)
        ),
        open_cases=case_counts["open_cases"],
        critical_open_cases=case_counts["critical_open_cases"],
    )
