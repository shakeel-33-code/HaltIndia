from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import TypedDict
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.evidence.types import (
    EvidenceSnapshotResponse,
    LaunchDecision,
    LaunchDecisionCreate,
    LaunchDecisionResponse,
    PilotParticipantCreate,
    PilotParticipantResponse,
)
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

admin_router = APIRouter(prefix="/v1/admin/evidence", tags=["admin-evidence"])
me_router = APIRouter(prefix="/v1/me/evidence", tags=["evidence"])


class EvidenceMetrics(TypedDict):
    published_parking: int
    published_stays: int
    corridor_searches: int
    corridor_zero_results: int
    search_success_rate: float | None
    confirmed_bookings: int
    cancelled_bookings: int
    cancellation_rate: float | None
    critical_open_cases: int
    invited_participants: int
    active_participants: int
    completed_participants: int
    withdrawn_participants: int


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(
            status_code=403,
            code="ADMIN_ROLE_REQUIRED",
            message="Administrator role required.",
        )


async def _corridor_exists(session: SessionDep, corridor_id: UUID) -> bool:
    result = await session.execute(
        text("SELECT EXISTS(SELECT 1 FROM pilot_corridors WHERE id=:id)"),
        {"id": corridor_id},
    )
    return bool(result.scalar_one())


async def _load_participant(session: SessionDep, participant_id: UUID) -> PilotParticipantResponse:
    result = await session.execute(
        text(
            "SELECT id,corridor_id,user_id,state,cohort_label,terms_version,invited_by_user_id,"
            "accepted_at,completed_at,withdrawn_at,created_at,updated_at "
            "FROM pilot_participants WHERE id=:id"
        ),
        {"id": participant_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PILOT_PARTICIPANT_NOT_FOUND",
            message="Pilot participant not found.",
        )
    return PilotParticipantResponse.model_validate(dict(row))


async def _load_snapshot(session: SessionDep, snapshot_id: UUID) -> EvidenceSnapshotResponse:
    result = await session.execute(
        text(
            "SELECT id,corridor_id,window_days,published_parking,published_stays,corridor_searches,"
            "corridor_zero_results,search_success_rate,confirmed_bookings,cancelled_bookings,"
            "cancellation_rate,critical_open_cases,invited_participants,active_participants,"
            "completed_participants,withdrawn_participants,min_published_supply,"
            "min_stage_gate_searches,min_search_success_rate,min_confirmed_bookings,"
            "max_critical_open_cases,min_active_participants,min_completed_participants,"
            "max_cancellation_rate,expansion_ready,blockers,evidence_sha256,created_by_user_id,"
            "created_at FROM pilot_evidence_snapshots WHERE id=:id"
        ),
        {"id": snapshot_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PILOT_EVIDENCE_NOT_FOUND",
            message="Pilot evidence snapshot not found.",
        )
    return EvidenceSnapshotResponse.model_validate(dict(row))


async def _load_decision(session: SessionDep, decision_id: UUID) -> LaunchDecisionResponse:
    result = await session.execute(
        text(
            "SELECT id,corridor_id,evidence_snapshot_id,economic_snapshot_id,decision,rationale,"
            "decided_by_user_id,created_at FROM pilot_launch_decisions WHERE id=:id"
        ),
        {"id": decision_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PILOT_DECISION_NOT_FOUND",
            message="Pilot launch decision not found.",
        )
    return LaunchDecisionResponse.model_validate(dict(row))


@admin_router.post(
    "/corridors/{corridor_id}/participants",
    response_model=PilotParticipantResponse,
    status_code=201,
    operation_id="invitePilotParticipant",
)
async def invite_participant(
    corridor_id: UUID,
    payload: PilotParticipantCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotParticipantResponse:
    _require_admin(current_user)
    if not await _corridor_exists(session, corridor_id):
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    user = await session.execute(text("SELECT id FROM users WHERE id=:id"), {"id": payload.user_id})
    if user.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="USER_NOT_FOUND", message="User not found.")
    participant_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO pilot_participants "
                "(id,corridor_id,user_id,cohort_label,terms_version,invited_by_user_id) VALUES "
                "(:id,:corridor_id,:user_id,:cohort,:terms,:invited_by)"
            ),
            {
                "id": participant_id,
                "corridor_id": corridor_id,
                "user_id": payload.user_id,
                "cohort": payload.cohort_label,
                "terms": payload.terms_version,
                "invited_by": current_user.id,
            },
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=payload.user_id,
            action="pilot.participant_invited",
            target_type="pilot_participant",
            target_id=participant_id,
            metadata={"corridor_id": str(corridor_id), "cohort": payload.cohort_label},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="PILOT_PARTICIPANT_EXISTS",
            message="This user is already enrolled in the corridor pilot.",
        ) from None
    return await _load_participant(session, participant_id)


@admin_router.get(
    "/corridors/{corridor_id}/participants",
    response_model=list[PilotParticipantResponse],
    operation_id="listPilotParticipants",
)
async def list_participants(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[PilotParticipantResponse]:
    _require_admin(current_user)
    if not await _corridor_exists(session, corridor_id):
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    result = await session.execute(
        text(
            "SELECT id FROM pilot_participants WHERE corridor_id=:corridor_id "
            "ORDER BY created_at DESC,id DESC"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_participant(session, row[0]) for row in result.all()]


@me_router.post(
    "/corridors/{corridor_id}/participation/accept",
    response_model=PilotParticipantResponse,
    operation_id="acceptMyPilotParticipation",
)
async def accept_participation(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotParticipantResponse:
    result = await session.execute(
        text(
            "UPDATE pilot_participants p SET state='active',"
            "accepted_at=COALESCE(p.accepted_at,now()),withdrawn_at=NULL,updated_at=now() "
            "FROM pilot_corridors c WHERE p.corridor_id=:corridor_id AND p.user_id=:uid "
            "AND p.state='invited' AND c.id=p.corridor_id AND c.state='active' "
            "RETURNING p.id"
        ),
        {"corridor_id": corridor_id, "uid": current_user.id},
    )
    participant_id = result.scalar_one_or_none()
    if participant_id is None:
        raise ApiError(
            status_code=409,
            code="PILOT_INVITATION_NOT_ACTIVE",
            message="An active pilot invitation is required.",
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.participant_accepted",
        target_type="pilot_participant",
        target_id=participant_id,
        metadata={"corridor_id": str(corridor_id)},
    )
    await session.commit()
    return await _load_participant(session, participant_id)


@me_router.post(
    "/corridors/{corridor_id}/participation/withdraw",
    response_model=PilotParticipantResponse,
    operation_id="withdrawMyPilotParticipation",
)
async def withdraw_participation(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotParticipantResponse:
    result = await session.execute(
        text(
            "UPDATE pilot_participants SET state='withdrawn',withdrawn_at=now(),updated_at=now() "
            "WHERE corridor_id=:corridor_id AND user_id=:uid AND state IN ('invited','active') "
            "RETURNING id"
        ),
        {"corridor_id": corridor_id, "uid": current_user.id},
    )
    participant_id = result.scalar_one_or_none()
    if participant_id is None:
        raise ApiError(
            status_code=409,
            code="PILOT_PARTICIPATION_NOT_WITHDRAWABLE",
            message="Only invited or active participation may be withdrawn.",
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.participant_withdrawn",
        target_type="pilot_participant",
        target_id=participant_id,
        metadata={"corridor_id": str(corridor_id)},
    )
    await session.commit()
    return await _load_participant(session, participant_id)


@admin_router.post(
    "/participants/{participant_id}/complete",
    response_model=PilotParticipantResponse,
    operation_id="completePilotParticipant",
)
async def complete_participant(
    participant_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PilotParticipantResponse:
    _require_admin(current_user)
    result = await session.execute(
        text(
            "UPDATE pilot_participants SET state='completed',completed_at=now(),updated_at=now() "
            "WHERE id=:id AND state='active' RETURNING id,user_id,corridor_id"
        ),
        {"id": participant_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=409,
            code="PILOT_PARTICIPANT_NOT_ACTIVE",
            message="Only active pilot participation may be completed.",
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=row["user_id"],
        action="pilot.participant_completed",
        target_type="pilot_participant",
        target_id=participant_id,
        metadata={"corridor_id": str(row["corridor_id"])},
    )
    await session.commit()
    return await _load_participant(session, participant_id)


async def _collect_metrics(
    session: SessionDep, corridor_id: UUID, window_days: int
) -> EvidenceMetrics:
    corridor = await session.execute(
        text(
            "SELECT min_latitude,min_longitude,max_latitude,max_longitude "
            "FROM pilot_corridors WHERE id=:id"
        ),
        {"id": corridor_id},
    )
    row = corridor.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    since = datetime.now(UTC) - timedelta(days=window_days)
    bounds = {
        "min_lat": row["min_latitude"],
        "min_lon": row["min_longitude"],
        "max_lat": row["max_latitude"],
        "max_lon": row["max_longitude"],
    }
    envelope = "ST_MakeEnvelope(:min_lon,:min_lat,:max_lon,:max_lat,4326)"
    parking = await session.execute(
        text(
            "SELECT count(*)::int FROM parking_listings l JOIN properties p ON p.id=l.property_id "
            "WHERE l.state='published' AND l.verification_state='approved' "
            "AND l.approved_revision=l.verification_revision "
            "AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        bounds,
    )
    stays = await session.execute(
        text(
            "SELECT count(*)::int FROM stay_listings s JOIN properties p ON p.id=s.property_id "
            "WHERE s.state='published' AND s.verification_state='approved' "
            "AND s.approved_revision=s.verification_revision "
            "AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        bounds,
    )
    events = await session.execute(
        text(
            "SELECT count(*)::int AS searches,"
            "count(*) FILTER (WHERE outcome='zero_results')::int AS zero_results "
            "FROM pilot_events WHERE corridor_id=:corridor_id AND created_at>=:since "
            "AND event_type='corridor_search_completed'"
        ),
        {"corridor_id": corridor_id, "since": since},
    )
    event_counts = events.mappings().one()
    bookings = await session.execute(
        text(
            "SELECT count(*) FILTER (WHERE b.status='confirmed')::int AS confirmed,"
            "count(*) FILTER (WHERE b.status='cancelled')::int AS cancelled "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE b.created_at>=:since AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        {"since": since, **bounds},
    )
    booking_counts = bookings.mappings().one()
    cases = await session.execute(
        text(
            "SELECT count(*)::int FROM pilot_cases WHERE corridor_id=:corridor_id "
            "AND state IN ('open','in_review') AND severity='critical'"
        ),
        {"corridor_id": corridor_id},
    )
    participants = await session.execute(
        text(
            "SELECT count(*) FILTER (WHERE state='invited')::int AS invited,"
            "count(*) FILTER (WHERE state='active')::int AS active,"
            "count(*) FILTER (WHERE state='completed')::int AS completed,"
            "count(*) FILTER (WHERE state='withdrawn')::int AS withdrawn "
            "FROM pilot_participants WHERE corridor_id=:corridor_id"
        ),
        {"corridor_id": corridor_id},
    )
    participant_counts = participants.mappings().one()
    searches = int(event_counts["searches"])
    zero_results = int(event_counts["zero_results"])
    confirmed = int(booking_counts["confirmed"])
    cancelled = int(booking_counts["cancelled"])
    booking_total = confirmed + cancelled
    return {
        "published_parking": int(parking.scalar_one()),
        "published_stays": int(stays.scalar_one()),
        "corridor_searches": searches,
        "corridor_zero_results": zero_results,
        "search_success_rate": (
            None if searches == 0 else round((searches - zero_results) / searches, 4)
        ),
        "confirmed_bookings": confirmed,
        "cancelled_bookings": cancelled,
        "cancellation_rate": None if booking_total == 0 else round(cancelled / booking_total, 4),
        "critical_open_cases": int(cases.scalar_one()),
        "invited_participants": int(participant_counts["invited"]),
        "active_participants": int(participant_counts["active"]),
        "completed_participants": int(participant_counts["completed"]),
        "withdrawn_participants": int(participant_counts["withdrawn"]),
    }


def _blockers(metrics: EvidenceMetrics) -> list[str]:
    settings = get_settings()
    blockers: list[str] = []
    supply = int(metrics["published_parking"]) + int(metrics["published_stays"])
    if supply < settings.pilot_min_published_supply:
        blockers.append("published_supply_below_threshold")
    if int(metrics["corridor_searches"]) < settings.pilot_min_stage_gate_searches:
        blockers.append("insufficient_search_volume")
    search_rate = metrics["search_success_rate"]
    if search_rate is None or float(search_rate) < settings.pilot_min_search_success_rate:
        blockers.append("search_success_below_threshold")
    if int(metrics["confirmed_bookings"]) < settings.pilot_min_confirmed_bookings:
        blockers.append("confirmed_bookings_below_threshold")
    if int(metrics["critical_open_cases"]) > settings.pilot_max_critical_open_cases:
        blockers.append("critical_open_cases_above_threshold")
    if int(metrics["active_participants"]) < settings.pilot_min_active_participants:
        blockers.append("active_participants_below_threshold")
    if int(metrics["completed_participants"]) < settings.pilot_min_completed_participants:
        blockers.append("completed_participants_below_threshold")
    cancellation_rate = metrics["cancellation_rate"]
    if (
        cancellation_rate is not None
        and float(cancellation_rate) > settings.pilot_max_cancellation_rate
    ):
        blockers.append("cancellation_rate_above_threshold")
    return blockers


@admin_router.post(
    "/corridors/{corridor_id}/snapshots",
    response_model=EvidenceSnapshotResponse,
    status_code=201,
    operation_id="createPilotEvidenceSnapshot",
)
async def create_snapshot(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    window_days: int = Query(default=14, ge=1, le=90),
) -> EvidenceSnapshotResponse:
    _require_admin(current_user)
    metrics = await _collect_metrics(session, corridor_id, window_days)
    settings = get_settings()
    blockers = _blockers(metrics)
    thresholds = {
        "min_published_supply": settings.pilot_min_published_supply,
        "min_stage_gate_searches": settings.pilot_min_stage_gate_searches,
        "min_search_success_rate": settings.pilot_min_search_success_rate,
        "min_confirmed_bookings": settings.pilot_min_confirmed_bookings,
        "max_critical_open_cases": settings.pilot_max_critical_open_cases,
        "min_active_participants": settings.pilot_min_active_participants,
        "min_completed_participants": settings.pilot_min_completed_participants,
        "max_cancellation_rate": settings.pilot_max_cancellation_rate,
    }
    digest_source = {
        "corridor_id": str(corridor_id),
        "window_days": window_days,
        "metrics": metrics,
        "thresholds": thresholds,
        "blockers": blockers,
    }
    digest = hashlib.sha256(
        json.dumps(digest_source, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    snapshot_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO pilot_evidence_snapshots "
            "(id,corridor_id,window_days,published_parking,published_stays,corridor_searches,"
            "corridor_zero_results,search_success_rate,confirmed_bookings,cancelled_bookings,"
            "cancellation_rate,critical_open_cases,invited_participants,active_participants,"
            "completed_participants,withdrawn_participants,min_published_supply,"
            "min_stage_gate_searches,min_search_success_rate,min_confirmed_bookings,"
            "max_critical_open_cases,min_active_participants,min_completed_participants,"
            "max_cancellation_rate,expansion_ready,blockers,evidence_sha256,created_by_user_id) "
            "VALUES (:id,:corridor_id,:window_days,:published_parking,:published_stays,"
            ":corridor_searches,:corridor_zero_results,:search_success_rate,:confirmed_bookings,"
            ":cancelled_bookings,:cancellation_rate,:critical_open_cases,:invited_participants,"
            ":active_participants,:completed_participants,:withdrawn_participants,"
            ":min_published_supply,:min_stage_gate_searches,:min_search_success_rate,"
            ":min_confirmed_bookings,:max_critical_open_cases,:min_active_participants,"
            ":min_completed_participants,:max_cancellation_rate,:expansion_ready,:blockers,"
            ":evidence_sha256,:created_by_user_id)"
        ),
        {
            "id": snapshot_id,
            "corridor_id": corridor_id,
            "window_days": window_days,
            **metrics,
            **thresholds,
            "expansion_ready": not blockers,
            "blockers": blockers,
            "evidence_sha256": digest,
            "created_by_user_id": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.evidence_snapshot_created",
        target_type="pilot_evidence_snapshot",
        target_id=snapshot_id,
        metadata={
            "corridor_id": str(corridor_id),
            "window_days": window_days,
            "expansion_ready": not blockers,
            "evidence_sha256": digest,
        },
    )
    await session.commit()
    return await _load_snapshot(session, snapshot_id)


@admin_router.get(
    "/corridors/{corridor_id}/snapshots",
    response_model=list[EvidenceSnapshotResponse],
    operation_id="listPilotEvidenceSnapshots",
)
async def list_snapshots(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[EvidenceSnapshotResponse]:
    _require_admin(current_user)
    result = await session.execute(
        text(
            "SELECT id FROM pilot_evidence_snapshots WHERE corridor_id=:corridor_id "
            "ORDER BY created_at DESC,id DESC LIMIT 100"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_snapshot(session, row[0]) for row in result.all()]


@admin_router.post(
    "/corridors/{corridor_id}/decisions",
    response_model=LaunchDecisionResponse,
    status_code=201,
    operation_id="recordPilotLaunchDecision",
)
async def record_decision(
    corridor_id: UUID,
    payload: LaunchDecisionCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> LaunchDecisionResponse:
    _require_admin(current_user)
    snapshot = await _load_snapshot(session, payload.evidence_snapshot_id)
    if snapshot.corridor_id != corridor_id:
        raise ApiError(
            status_code=422,
            code="PILOT_EVIDENCE_CORRIDOR_MISMATCH",
            message="Evidence snapshot belongs to a different corridor.",
        )
    if payload.decision is LaunchDecision.EXPAND and not snapshot.expansion_ready:
        raise ApiError(
            status_code=409,
            code="PILOT_EXPANSION_GATE_NOT_MET",
            message=(
                "Expansion cannot be recorded until the selected evidence snapshot "
                "passes all gates."
            ),
        )
    if payload.decision is LaunchDecision.EXPAND:
        if payload.economic_snapshot_id is None:
            raise ApiError(
                status_code=409,
                code="PILOT_ECONOMIC_EVIDENCE_REQUIRED",
                message="Expansion requires a corridor unit-economics snapshot.",
            )
        economics_result = await session.execute(
            text(
                "SELECT corridor_id,economics_ready FROM pilot_economic_snapshots WHERE id=:id"
            ),
            {"id": payload.economic_snapshot_id},
        )
        economics = economics_result.mappings().one_or_none()
        if economics is None:
            raise ApiError(
                status_code=404,
                code="PILOT_ECONOMIC_EVIDENCE_NOT_FOUND",
                message="Economic snapshot not found.",
            )
        if economics["corridor_id"] != corridor_id:
            raise ApiError(
                status_code=422,
                code="PILOT_ECONOMIC_CORRIDOR_MISMATCH",
                message="Economic snapshot belongs to a different corridor.",
            )
        if not bool(economics["economics_ready"]):
            raise ApiError(
                status_code=409,
                code="PILOT_ECONOMIC_GATE_NOT_MET",
                message="Expansion requires a passing unit-economics snapshot.",
            )
    decision_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO pilot_launch_decisions "
            "(id,corridor_id,evidence_snapshot_id,economic_snapshot_id,decision,rationale,"
            "decided_by_user_id) VALUES "
            "(:id,:corridor_id,:snapshot_id,:economic_snapshot_id,:decision,:rationale,:uid)"
        ),
        {
            "id": decision_id,
            "corridor_id": corridor_id,
            "snapshot_id": payload.evidence_snapshot_id,
            "economic_snapshot_id": payload.economic_snapshot_id,
            "decision": payload.decision.value,
            "rationale": payload.rationale,
            "uid": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="pilot.launch_decision_recorded",
        target_type="pilot_launch_decision",
        target_id=decision_id,
        metadata={
            "corridor_id": str(corridor_id),
            "snapshot_id": str(payload.evidence_snapshot_id),
            "economic_snapshot_id": (
                str(payload.economic_snapshot_id) if payload.economic_snapshot_id else None
            ),
            "decision": payload.decision.value,
        },
    )
    await session.commit()
    return await _load_decision(session, decision_id)


@admin_router.get(
    "/corridors/{corridor_id}/decisions",
    response_model=list[LaunchDecisionResponse],
    operation_id="listPilotLaunchDecisions",
)
async def list_decisions(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[LaunchDecisionResponse]:
    _require_admin(current_user)
    result = await session.execute(
        text(
            "SELECT id FROM pilot_launch_decisions WHERE corridor_id=:corridor_id "
            "ORDER BY created_at DESC,id DESC LIMIT 100"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_decision(session, row[0]) for row in result.all()]
