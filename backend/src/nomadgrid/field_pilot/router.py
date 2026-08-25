from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/admin/field-pilot", tags=["admin-field-pilot"])


class FieldPilotPlanCreate(BaseModel):
    version: int = Field(ge=1)
    primary_resource_type: str = Field(pattern="^(parking|stay)$")
    primary_persona: str = Field(min_length=2, max_length=120)
    acquisition_channel: str = Field(min_length=2, max_length=160)
    hypothesis: str = Field(min_length=10, max_length=1000)
    required_zones: list[str] = Field(min_length=1, max_length=20)
    min_host_interviews: int = Field(default=3, ge=1, le=100)
    min_traveller_interviews: int = Field(default=5, ge=1, le=200)
    min_verified_supply: int = Field(default=5, ge=1, le=1000)
    min_supply_per_zone: int = Field(default=1, ge=1, le=100)
    min_fallback_per_zone: int = Field(default=1, ge=0, le=100)
    min_active_participants: int = Field(default=5, ge=1, le=1000)
    min_completed_concierge_sessions: int = Field(default=3, ge=1, le=1000)
    min_completed_bookings: int = Field(default=3, ge=1, le=1000)
    target_start_at: datetime | None = None
    target_end_at: datetime | None = None

    @model_validator(mode="after")
    def validate_plan(self) -> FieldPilotPlanCreate:
        zones = [item.strip() for item in self.required_zones if item.strip()]
        if not zones or len(set(zones)) != len(zones):
            raise ValueError("required_zones must contain unique non-empty labels")
        if self.min_fallback_per_zone > self.min_supply_per_zone:
            raise ValueError("fallback target cannot exceed supply target per zone")
        if self.target_start_at and self.target_end_at and self.target_end_at <= self.target_start_at:
            raise ValueError("target_end_at must be after target_start_at")
        self.required_zones = zones
        return self


class FieldPilotPlanResponse(FieldPilotPlanCreate):
    id: UUID
    corridor_id: UUID
    state: str
    approval_evidence_ref: str | None = None
    approved_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ApprovalRequest(BaseModel):
    evidence_ref: str = Field(min_length=3, max_length=240)


class InterviewCreate(BaseModel):
    audience: str = Field(pattern="^(host|traveller)$")
    topic: str = Field(pattern="^(booking|safety|pricing|trust|routing|support|quality|other)$")
    persona: str = Field(min_length=2, max_length=120)
    summary: str = Field(min_length=5, max_length=1000)
    objections: list[str] = Field(default_factory=list, max_length=30)
    evidence_ref: str = Field(min_length=3, max_length=240)
    observed_at: datetime


class InterviewResponse(InterviewCreate):
    id: UUID
    plan_id: UUID
    created_at: datetime


class SupplyCandidateCreate(BaseModel):
    zone_label: str = Field(min_length=1, max_length=120)
    candidate_label: str = Field(min_length=2, max_length=160)
    source_channel: str = Field(min_length=2, max_length=160)
    resource_type: str = Field(pattern="^(parking|stay)$")
    is_fallback: bool = False
    evidence_ref: str | None = Field(default=None, max_length=240)


class SupplyCandidateUpdate(BaseModel):
    state: str = Field(pattern="^(identified|contacted|onboarding|linked|declined)$")
    resource_id: UUID | None = None
    is_fallback: bool | None = None
    evidence_ref: str | None = Field(default=None, max_length=240)


class SupplyCandidateResponse(SupplyCandidateCreate):
    id: UUID
    plan_id: UUID
    state: str
    resource_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class ConciergeSessionCreate(BaseModel):
    participant_id: UUID
    booking_id: UUID | None = None
    idempotency_key: str = Field(min_length=8, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class ConciergeSessionUpdate(BaseModel):
    state: str = Field(pattern="^(planned|active|completed|failed|cancelled)$")
    booking_id: UUID | None = None
    failure_code: str | None = Field(default=None, max_length=80)
    evidence_ref: str | None = Field(default=None, max_length=240)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_state(self) -> ConciergeSessionUpdate:
        if self.state == "failed" and not self.failure_code:
            raise ValueError("failed sessions require failure_code")
        return self


class ConciergeSessionResponse(BaseModel):
    id: UUID
    plan_id: UUID
    participant_id: UUID
    booking_id: UUID | None
    state: str
    failure_code: str | None
    evidence_ref: str | None
    notes: str | None
    idempotency_key: str
    supervisor_user_id: UUID
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FieldPilotReadiness(BaseModel):
    plan_id: UUID
    corridor_id: UUID
    state: str
    host_interviews: int
    traveller_interviews: int
    verified_supply: int
    zones_meeting_supply: int
    zones_meeting_fallback: int
    required_zone_count: int
    active_participants: int
    completed_concierge_sessions: int
    completed_bookings: int
    readiness_met: bool
    blockers: list[str]


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403, code="ADMIN_ROLE_REQUIRED", message="Administrator role required.")


async def _load_plan(session: SessionDep, plan_id: UUID) -> FieldPilotPlanResponse:
    result = await session.execute(text("SELECT * FROM field_pilot_plans WHERE id=:id"), {"id": plan_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="FIELD_PILOT_PLAN_NOT_FOUND", message="Field pilot plan not found.")
    return FieldPilotPlanResponse.model_validate(dict(row))


async def _load_candidate(session: SessionDep, candidate_id: UUID) -> SupplyCandidateResponse:
    result = await session.execute(text("SELECT * FROM field_supply_candidates WHERE id=:id"), {"id": candidate_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="FIELD_SUPPLY_CANDIDATE_NOT_FOUND", message="Supply candidate not found.")
    return SupplyCandidateResponse.model_validate(dict(row))


async def _load_session(session: SessionDep, session_id: UUID) -> ConciergeSessionResponse:
    result = await session.execute(text("SELECT * FROM field_concierge_sessions WHERE id=:id"), {"id": session_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CONCIERGE_SESSION_NOT_FOUND", message="Concierge session not found.")
    return ConciergeSessionResponse.model_validate(dict(row))


@router.post("/corridors/{corridor_id}/plans", response_model=FieldPilotPlanResponse, status_code=201)
async def create_plan(corridor_id: UUID, payload: FieldPilotPlanCreate, session: SessionDep, current_user: CurrentUserDep) -> FieldPilotPlanResponse:
    _require_admin(current_user)
    corridor = await session.execute(text("SELECT id FROM pilot_corridors WHERE id=:id AND state<>'retired'"), {"id": corridor_id})
    if corridor.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    plan_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO field_pilot_plans (id,corridor_id,version,primary_resource_type,primary_persona,"
                "acquisition_channel,hypothesis,required_zones,min_host_interviews,min_traveller_interviews,"
                "min_verified_supply,min_supply_per_zone,min_fallback_per_zone,min_active_participants,"
                "min_completed_concierge_sessions,min_completed_bookings,target_start_at,target_end_at,created_by_user_id) "
                "VALUES (:id,:c,:version,:resource,:persona,:channel,:hypothesis,:zones,:host_i,:trav_i,:supply,"
                ":per_zone,:fallback,:participants,:sessions,:bookings,:start,:end,:uid)"
            ),
            {"id": plan_id, "c": corridor_id, "version": payload.version, "resource": payload.primary_resource_type,
             "persona": payload.primary_persona, "channel": payload.acquisition_channel, "hypothesis": payload.hypothesis,
             "zones": payload.required_zones, "host_i": payload.min_host_interviews, "trav_i": payload.min_traveller_interviews,
             "supply": payload.min_verified_supply, "per_zone": payload.min_supply_per_zone,
             "fallback": payload.min_fallback_per_zone, "participants": payload.min_active_participants,
             "sessions": payload.min_completed_concierge_sessions, "bookings": payload.min_completed_bookings,
             "start": payload.target_start_at, "end": payload.target_end_at, "uid": current_user.id},
        )
        await append_audit_record(session, actor_user_id=current_user.id, subject_user_id=current_user.id,
                                  action="field_pilot.plan_created", target_type="field_pilot_plan", target_id=plan_id,
                                  metadata={"corridor_id": str(corridor_id), "version": payload.version})
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(status_code=409, code="FIELD_PILOT_PLAN_EXISTS", message="Pilot plan version already exists.") from exc
    return await _load_plan(session, plan_id)


@router.get("/corridors/{corridor_id}/plans", response_model=list[FieldPilotPlanResponse])
async def list_plans(corridor_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> list[FieldPilotPlanResponse]:
    _require_admin(current_user)
    result = await session.execute(text("SELECT id FROM field_pilot_plans WHERE corridor_id=:c ORDER BY version DESC"), {"c": corridor_id})
    return [await _load_plan(session, row[0]) for row in result.all()]


@router.post("/plans/{plan_id}/approve", response_model=FieldPilotPlanResponse)
async def approve_plan(plan_id: UUID, payload: ApprovalRequest, session: SessionDep, current_user: CurrentUserDep) -> FieldPilotPlanResponse:
    _require_admin(current_user)
    updated = await session.execute(
        text("UPDATE field_pilot_plans SET state='approved',approval_evidence_ref=:ref,approved_by_user_id=:uid,approved_at=now(),updated_at=now() WHERE id=:id AND state='draft' RETURNING id"),
        {"id": plan_id, "ref": payload.evidence_ref, "uid": current_user.id},
    )
    if updated.scalar_one_or_none() is None:
        raise ApiError(status_code=409, code="FIELD_PILOT_PLAN_NOT_DRAFT", message="Only a draft pilot plan can be approved.")
    await session.commit()
    return await _load_plan(session, plan_id)


@router.post("/plans/{plan_id}/start", response_model=FieldPilotPlanResponse)
async def start_plan(plan_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> FieldPilotPlanResponse:
    _require_admin(current_user)
    updated = await session.execute(
        text("UPDATE field_pilot_plans p SET state='running',started_by_user_id=:uid,started_at=now(),updated_at=now() FROM pilot_corridors c WHERE p.id=:id AND p.state='approved' AND c.id=p.corridor_id AND c.state='active' RETURNING p.id"),
        {"id": plan_id, "uid": current_user.id},
    )
    if updated.scalar_one_or_none() is None:
        raise ApiError(status_code=409, code="FIELD_PILOT_START_BLOCKED", message="Approved plan and active corridor are required.")
    await session.commit()
    return await _load_plan(session, plan_id)


@router.post("/plans/{plan_id}/interviews", response_model=InterviewResponse, status_code=201)
async def record_interview(plan_id: UUID, payload: InterviewCreate, session: SessionDep, current_user: CurrentUserDep) -> InterviewResponse:
    _require_admin(current_user)
    await _load_plan(session, plan_id)
    interview_id = uuid4()
    await session.execute(
        text("INSERT INTO field_pilot_interviews (id,plan_id,audience,topic,persona,summary,objections,evidence_ref,observed_at,recorded_by_user_id) VALUES (:id,:plan,:audience,:topic,:persona,:summary,:objections,:ref,:observed,:uid)"),
        {"id": interview_id, "plan": plan_id, "audience": payload.audience, "topic": payload.topic, "persona": payload.persona,
         "summary": payload.summary, "objections": payload.objections, "ref": payload.evidence_ref,
         "observed": payload.observed_at, "uid": current_user.id},
    )
    await session.commit()
    result = await session.execute(text("SELECT id,plan_id,audience,topic,persona,summary,objections,evidence_ref,observed_at,created_at FROM field_pilot_interviews WHERE id=:id"), {"id": interview_id})
    return InterviewResponse.model_validate(dict(result.mappings().one()))


@router.post("/plans/{plan_id}/supply", response_model=SupplyCandidateResponse, status_code=201)
async def create_supply_candidate(plan_id: UUID, payload: SupplyCandidateCreate, session: SessionDep, current_user: CurrentUserDep) -> SupplyCandidateResponse:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    if payload.zone_label not in plan.required_zones:
        raise ApiError(status_code=422, code="FIELD_PILOT_ZONE_UNKNOWN", message="Candidate must belong to a required pilot zone.")
    candidate_id = uuid4()
    await session.execute(
        text("INSERT INTO field_supply_candidates (id,plan_id,zone_label,candidate_label,source_channel,resource_type,is_fallback,evidence_ref,created_by_user_id,updated_by_user_id) VALUES (:id,:plan,:zone,:label,:source,:resource,:fallback,:ref,:uid,:uid)"),
        {"id": candidate_id, "plan": plan_id, "zone": payload.zone_label, "label": payload.candidate_label,
         "source": payload.source_channel, "resource": payload.resource_type, "fallback": payload.is_fallback,
         "ref": payload.evidence_ref, "uid": current_user.id},
    )
    await session.commit()
    return await _load_candidate(session, candidate_id)


async def _validate_linked_resource(session: SessionDep, plan: FieldPilotPlanResponse, resource_id: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT br.resource_type,CASE WHEN br.resource_type='parking' THEN pl.state ELSE sl.state END AS state,"
            "CASE WHEN br.resource_type='parking' THEN pl.verification_state ELSE sl.verification_state END AS verification_state,"
            "CASE WHEN br.resource_type='parking' THEN pl.approved_revision=pl.verification_revision ELSE sl.approved_revision=sl.verification_revision END AS current_approval "
            "FROM bookable_resources br JOIN properties p ON p.id=br.property_id "
            "LEFT JOIN parking_listings pl ON pl.id=br.id LEFT JOIN stay_listings sl ON sl.id=br.id "
            "JOIN pilot_corridors c ON c.id=:corridor WHERE br.id=:resource AND br.resource_type=:kind "
            "AND ST_Y(p.location::geometry) BETWEEN c.min_latitude AND c.max_latitude "
            "AND ST_X(p.location::geometry) BETWEEN c.min_longitude AND c.max_longitude"
        ),
        {"corridor": plan.corridor_id, "resource": resource_id, "kind": plan.primary_resource_type},
    )
    row = result.mappings().one_or_none()
    if row is None or row["state"] != "published" or row["verification_state"] != "approved" or not row["current_approval"]:
        raise ApiError(status_code=422, code="FIELD_SUPPLY_NOT_VERIFIED", message="Linked supply must be current, verified, published and inside the corridor.")


@router.patch("/supply/{candidate_id}", response_model=SupplyCandidateResponse)
async def update_supply_candidate(candidate_id: UUID, payload: SupplyCandidateUpdate, session: SessionDep, current_user: CurrentUserDep) -> SupplyCandidateResponse:
    _require_admin(current_user)
    candidate = await _load_candidate(session, candidate_id)
    plan = await _load_plan(session, candidate.plan_id)
    resource_id = payload.resource_id if payload.resource_id is not None else candidate.resource_id
    if payload.state == "linked":
        if resource_id is None:
            raise ApiError(status_code=422, code="FIELD_SUPPLY_RESOURCE_REQUIRED", message="Linked supply requires a resource ID.")
        await _validate_linked_resource(session, plan, resource_id)
    await session.execute(
        text("UPDATE field_supply_candidates SET state=:state,resource_id=:resource,is_fallback=COALESCE(:fallback,is_fallback),evidence_ref=COALESCE(:ref,evidence_ref),updated_by_user_id=:uid,updated_at=now() WHERE id=:id"),
        {"id": candidate_id, "state": payload.state, "resource": resource_id, "fallback": payload.is_fallback,
         "ref": payload.evidence_ref, "uid": current_user.id},
    )
    await session.commit()
    return await _load_candidate(session, candidate_id)


@router.post("/plans/{plan_id}/sessions", response_model=ConciergeSessionResponse, status_code=201)
async def create_concierge_session(plan_id: UUID, payload: ConciergeSessionCreate, session: SessionDep, current_user: CurrentUserDep) -> ConciergeSessionResponse:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    participant = await session.execute(text("SELECT id FROM pilot_participants WHERE id=:id AND corridor_id=:c AND state IN ('active','completed')"), {"id": payload.participant_id, "c": plan.corridor_id})
    if participant.scalar_one_or_none() is None:
        raise ApiError(status_code=422, code="FIELD_PILOT_PARTICIPANT_INVALID", message="Active corridor participant required.")
    if payload.booking_id:
        booking = await session.execute(text("SELECT id FROM bookings WHERE id=:id AND corridor_id=:c"), {"id": payload.booking_id, "c": plan.corridor_id})
        if booking.scalar_one_or_none() is None:
            raise ApiError(status_code=422, code="FIELD_PILOT_BOOKING_INVALID", message="Booking must belong to the pilot corridor.")
    existing = await session.execute(text("SELECT id FROM field_concierge_sessions WHERE plan_id=:plan AND idempotency_key=:key"), {"plan": plan_id, "key": payload.idempotency_key})
    existing_id = existing.scalar_one_or_none()
    if existing_id:
        return await _load_session(session, existing_id)
    session_id = uuid4()
    await session.execute(
        text("INSERT INTO field_concierge_sessions (id,plan_id,participant_id,booking_id,idempotency_key,notes,supervisor_user_id) VALUES (:id,:plan,:participant,:booking,:key,:notes,:uid)"),
        {"id": session_id, "plan": plan_id, "participant": payload.participant_id, "booking": payload.booking_id,
         "key": payload.idempotency_key, "notes": payload.notes, "uid": current_user.id},
    )
    await session.commit()
    return await _load_session(session, session_id)


@router.patch("/sessions/{session_id}", response_model=ConciergeSessionResponse)
async def update_concierge_session(session_id: UUID, payload: ConciergeSessionUpdate, session: SessionDep, current_user: CurrentUserDep) -> ConciergeSessionResponse:
    _require_admin(current_user)
    current = await _load_session(session, session_id)
    plan = await _load_plan(session, current.plan_id)
    booking_id = payload.booking_id if payload.booking_id is not None else current.booking_id
    if booking_id:
        booking = await session.execute(text("SELECT id,status FROM bookings WHERE id=:id AND corridor_id=:c"), {"id": booking_id, "c": plan.corridor_id})
        booking_row = booking.mappings().one_or_none()
        if booking_row is None:
            raise ApiError(status_code=422, code="FIELD_PILOT_BOOKING_INVALID", message="Booking must belong to the pilot corridor.")
        if payload.state == "completed" and booking_row["status"] != "confirmed":
            raise ApiError(status_code=409, code="FIELD_PILOT_BOOKING_NOT_CONFIRMED", message="Completed concierge sessions with a booking require a confirmed booking.")
    now = datetime.now(UTC)
    await session.execute(
        text("UPDATE field_concierge_sessions SET state=:state,booking_id=:booking,failure_code=:failure,evidence_ref=COALESCE(:ref,evidence_ref),notes=COALESCE(:notes,notes),started_at=CASE WHEN :state='active' THEN COALESCE(started_at,:now) ELSE started_at END,completed_at=CASE WHEN :state IN ('completed','failed') THEN :now ELSE completed_at END,updated_at=:now WHERE id=:id"),
        {"id": session_id, "state": payload.state, "booking": booking_id, "failure": payload.failure_code,
         "ref": payload.evidence_ref, "notes": payload.notes, "now": now},
    )
    await session.commit()
    return await _load_session(session, session_id)


@router.get("/plans/{plan_id}/readiness", response_model=FieldPilotReadiness)
async def readiness(plan_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> FieldPilotReadiness:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    interviews = await session.execute(text("SELECT count(*) FILTER (WHERE audience='host')::int AS hosts,count(*) FILTER (WHERE audience='traveller')::int AS travellers FROM field_pilot_interviews WHERE plan_id=:id"), {"id": plan_id})
    interview_counts = interviews.mappings().one()
    supply = await session.execute(text("SELECT zone_label,count(*)::int AS supply,count(*) FILTER (WHERE is_fallback)::int AS fallback FROM field_supply_candidates WHERE plan_id=:id AND state='linked' GROUP BY zone_label"), {"id": plan_id})
    zone_counts = {str(row["zone_label"]): (int(row["supply"]), int(row["fallback"])) for row in supply.mappings().all()}
    verified_supply = sum(item[0] for item in zone_counts.values())
    zones_meeting_supply = sum(zone_counts.get(zone, (0, 0))[0] >= plan.min_supply_per_zone for zone in plan.required_zones)
    zones_meeting_fallback = sum(zone_counts.get(zone, (0, 0))[1] >= plan.min_fallback_per_zone for zone in plan.required_zones)
    participants = await session.execute(text("SELECT count(*)::int FROM pilot_participants WHERE corridor_id=:c AND state IN ('active','completed')"), {"c": plan.corridor_id})
    active_participants = int(participants.scalar_one())
    concierge = await session.execute(text("SELECT count(*) FILTER (WHERE state='completed')::int AS completed,count(*) FILTER (WHERE state='completed' AND booking_id IS NOT NULL)::int AS bookings FROM field_concierge_sessions WHERE plan_id=:id"), {"id": plan_id})
    concierge_counts = concierge.mappings().one()
    completed_sessions = int(concierge_counts["completed"])
    completed_bookings = int(concierge_counts["bookings"])
    blockers: list[str] = []
    if int(interview_counts["hosts"]) < plan.min_host_interviews: blockers.append("host_interviews_below_target")
    if int(interview_counts["travellers"]) < plan.min_traveller_interviews: blockers.append("traveller_interviews_below_target")
    if verified_supply < plan.min_verified_supply: blockers.append("verified_supply_below_target")
    if zones_meeting_supply < len(plan.required_zones): blockers.append("zone_supply_coverage_incomplete")
    if zones_meeting_fallback < len(plan.required_zones): blockers.append("fallback_coverage_incomplete")
    if active_participants < plan.min_active_participants: blockers.append("pilot_cohort_below_target")
    if completed_sessions < plan.min_completed_concierge_sessions: blockers.append("concierge_sessions_below_target")
    if completed_bookings < plan.min_completed_bookings: blockers.append("completed_bookings_below_target")
    return FieldPilotReadiness(plan_id=plan.id, corridor_id=plan.corridor_id, state=plan.state,
        host_interviews=int(interview_counts["hosts"]), traveller_interviews=int(interview_counts["travellers"]),
        verified_supply=verified_supply, zones_meeting_supply=zones_meeting_supply, zones_meeting_fallback=zones_meeting_fallback,
        required_zone_count=len(plan.required_zones), active_participants=active_participants,
        completed_concierge_sessions=completed_sessions, completed_bookings=completed_bookings,
        readiness_met=not blockers, blockers=blockers)


@router.post("/plans/{plan_id}/complete", response_model=FieldPilotPlanResponse)
async def complete_plan(plan_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> FieldPilotPlanResponse:
    _require_admin(current_user)
    status = await readiness(plan_id, session, current_user)
    if not status.readiness_met:
        raise ApiError(status_code=409, code="FIELD_PILOT_READINESS_NOT_MET", message="Field pilot readiness targets are not met.")
    updated = await session.execute(text("UPDATE field_pilot_plans SET state='completed',completed_by_user_id=:uid,completed_at=now(),updated_at=now() WHERE id=:id AND state='running' RETURNING id"), {"id": plan_id, "uid": current_user.id})
    if updated.scalar_one_or_none() is None:
        raise ApiError(status_code=409, code="FIELD_PILOT_NOT_RUNNING", message="Only a running pilot plan can be completed.")
    await session.commit()
    return await _load_plan(session, plan_id)
