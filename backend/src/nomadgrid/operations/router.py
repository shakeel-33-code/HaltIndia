from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/admin/operations", tags=["admin-operations"])
public_router = APIRouter(prefix="/v1/operations", tags=["operations"])


class OperationFunction(StrEnum):
    OPERATIONS = "operations"
    SUPPORT = "support"
    TRUST = "trust"
    FINANCE = "finance"
    SUPPLY = "supply"
    COMPLIANCE = "compliance"


class WorkItemState(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class OwnerUpsert(BaseModel):
    user_id: UUID


class OwnerResponse(BaseModel):
    corridor_id: UUID
    function: OperationFunction
    user_id: UUID
    assigned_at: datetime


class WorkItemResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    category: str
    severity: str
    dedupe_key: str
    title: str
    source_type: str | None
    source_id: UUID | None
    state: WorkItemState
    due_at: datetime | None
    assigned_user_id: UUID | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class WorkItemUpdate(BaseModel):
    state: WorkItemState | None = None
    assigned_user_id: UUID | None = None


class ScanResponse(BaseModel):
    corridor_id: UUID
    created_items: int
    active_items: int


class HealthSnapshotResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    window_days: int
    active: bool
    missing_attestations: int
    open_critical_cases: int
    open_work_items: int
    confirmed_bookings: int
    cancelled_bookings: int
    published_supply: int
    health_state: str
    blockers: list[str]
    created_at: datetime


class ActiveCorridorResponse(BaseModel):
    id: UUID
    code: str
    version: int
    name: str
    acquisition_cohort: str
    activated_at: datetime | None


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403, code="ADMIN_ROLE_REQUIRED", message="Administrator role required.")


async def _require_corridor(session: SessionDep, corridor_id: UUID) -> dict[str, object]:
    result = await session.execute(
        text(
            "SELECT id,code,version,name,state,min_latitude,min_longitude,max_latitude,max_longitude "
            "FROM pilot_corridors WHERE id=:id"
        ),
        {"id": corridor_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    return dict(row)


@public_router.get("/active-corridors", response_model=list[ActiveCorridorResponse], operation_id="listActiveCorridors")
async def active_corridors(session: SessionDep) -> list[ActiveCorridorResponse]:
    rows = await session.execute(
        text(
            "SELECT id,code,version,name,acquisition_cohort,activated_at FROM pilot_corridors "
            "WHERE state='active' ORDER BY activated_at DESC NULLS LAST,id"
        )
    )
    return [ActiveCorridorResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@router.put(
    "/corridors/{corridor_id}/owners/{function}",
    response_model=OwnerResponse,
    operation_id="upsertCorridorOperationOwner",
)
async def upsert_owner(
    corridor_id: UUID,
    function: OperationFunction,
    payload: OwnerUpsert,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OwnerResponse:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    user = await session.execute(text("SELECT 1 FROM users WHERE id=:id AND status='active'"), {"id": payload.user_id})
    if user.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="USER_NOT_FOUND", message="Active user not found.")
    await session.execute(
        text(
            "INSERT INTO corridor_operation_owners (corridor_id,function,user_id,assigned_by_user_id) "
            "VALUES (:corridor_id,:function,:user_id,:actor) ON CONFLICT (corridor_id,function) DO UPDATE SET "
            "user_id=EXCLUDED.user_id,assigned_by_user_id=EXCLUDED.assigned_by_user_id,assigned_at=now()"
        ),
        {"corridor_id": corridor_id, "function": function.value, "user_id": payload.user_id, "actor": current_user.id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=payload.user_id,
        action="operations.owner_assigned",
        target_type="pilot_corridor",
        target_id=corridor_id,
        metadata={"function": function.value},
    )
    await session.commit()
    row = await session.execute(
        text("SELECT corridor_id,function,user_id,assigned_at FROM corridor_operation_owners WHERE corridor_id=:c AND function=:f"),
        {"c": corridor_id, "f": function.value},
    )
    return OwnerResponse.model_validate(dict(row.mappings().one()))


@router.get(
    "/corridors/{corridor_id}/owners",
    response_model=list[OwnerResponse],
    operation_id="listCorridorOperationOwners",
)
async def list_owners(corridor_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> list[OwnerResponse]:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    rows = await session.execute(
        text("SELECT corridor_id,function,user_id,assigned_at FROM corridor_operation_owners WHERE corridor_id=:c ORDER BY function"),
        {"c": corridor_id},
    )
    return [OwnerResponse.model_validate(dict(row)) for row in rows.mappings().all()]


async def _upsert_work_item(
    session: SessionDep,
    *,
    corridor_id: UUID,
    category: str,
    severity: str,
    dedupe_key: str,
    title: str,
    source_type: str | None = None,
    source_id: UUID | None = None,
    due_at: datetime | None = None,
) -> bool:
    result = await session.execute(
        text(
            "INSERT INTO operation_work_items "
            "(id,corridor_id,category,severity,dedupe_key,title,source_type,source_id,due_at) "
            "VALUES (:id,:corridor_id,:category,:severity,:dedupe_key,:title,:source_type,:source_id,:due_at) "
            "ON CONFLICT (corridor_id,dedupe_key) WHERE state IN ('open','in_progress') DO NOTHING RETURNING id"
        ),
        {
            "id": uuid4(),
            "corridor_id": corridor_id,
            "category": category,
            "severity": severity,
            "dedupe_key": dedupe_key,
            "title": title,
            "source_type": source_type,
            "source_id": source_id,
            "due_at": due_at,
        },
    )
    return result.scalar_one_or_none() is not None


@router.post(
    "/corridors/{corridor_id}/scan",
    response_model=ScanResponse,
    operation_id="scanCorridorOperations",
)
async def scan_corridor(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ScanResponse:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    created = 0
    now = datetime.now(UTC)
    attestations = await session.execute(
        text(
            "SELECT id,kind,state,expires_at FROM pilot_activation_attestations WHERE corridor_id=:c"
        ),
        {"c": corridor_id},
    )
    for row in attestations.mappings().all():
        expired = row["state"] != "approved" or (row["expires_at"] is not None and row["expires_at"] <= now)
        expiring = row["expires_at"] is not None and now < row["expires_at"] <= now + timedelta(days=7)
        if expired or expiring:
            severity = "critical" if expired else "warning"
            created += int(
                await _upsert_work_item(
                    session,
                    corridor_id=corridor_id,
                    category="activation",
                    severity=severity,
                    dedupe_key=f"attestation:{row['kind']}",
                    title=f"Activation attestation requires review: {row['kind']}",
                    source_type="pilot_activation_attestation",
                    source_id=row["id"],
                    due_at=row["expires_at"],
                )
            )
    cases = await session.execute(
        text(
            "SELECT id,severity FROM pilot_cases WHERE corridor_id=:c AND state IN ('open','in_review')"
        ),
        {"c": corridor_id},
    )
    for row in cases.mappings().all():
        if row["severity"] in {"high", "critical"}:
            created += int(
                await _upsert_work_item(
                    session,
                    corridor_id=corridor_id,
                    category="support",
                    severity="critical" if row["severity"] == "critical" else "warning",
                    dedupe_key=f"pilot-case:{row['id']}",
                    title="High-severity pilot case requires ownership",
                    source_type="pilot_case",
                    source_id=row["id"],
                )
            )
    calendars = await session.execute(
        text(
            "SELECT s.id FROM external_calendar_sources s JOIN inventory_units i ON i.id=s.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id JOIN properties p ON p.id=br.property_id "
            "JOIN pilot_corridors c ON c.id=:c WHERE s.state='active' AND "
            "ST_Y(p.location::geometry) BETWEEN c.min_latitude AND c.max_latitude AND "
            "ST_X(p.location::geometry) BETWEEN c.min_longitude AND c.max_longitude AND "
            "(s.last_import_status='failed' OR s.last_imported_at IS NULL OR s.last_imported_at<now()-interval '24 hours')"
        ),
        {"c": corridor_id},
    )
    for row in calendars.mappings().all():
        created += int(
            await _upsert_work_item(
                session,
                corridor_id=corridor_id,
                category="calendar",
                severity="warning",
                dedupe_key=f"calendar:{row['id']}",
                title="Professional-host calendar source is stale or failed",
                source_type="external_calendar_source",
                source_id=row["id"],
            )
        )
    await session.commit()
    active = await session.execute(
        text("SELECT count(*)::int FROM operation_work_items WHERE corridor_id=:c AND state IN ('open','in_progress')"),
        {"c": corridor_id},
    )
    return ScanResponse(corridor_id=corridor_id, created_items=created, active_items=int(active.scalar_one()))


@router.get("/work-items", response_model=list[WorkItemResponse], operation_id="listOperationWorkItems")
async def list_work_items(
    session: SessionDep,
    current_user: CurrentUserDep,
    corridor_id: UUID | None = Query(default=None),
    state: WorkItemState | None = Query(default=None),
) -> list[WorkItemResponse]:
    _require_admin(current_user)
    clauses: list[str] = []
    params: dict[str, object] = {}
    if corridor_id is not None:
        clauses.append("corridor_id=:corridor_id")
        params["corridor_id"] = corridor_id
    if state is not None:
        clauses.append("state=:state")
        params["state"] = state.value
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = await session.execute(
        text("SELECT * FROM operation_work_items" + where + " ORDER BY created_at DESC,id DESC LIMIT 1000"),
        params,
    )
    return [WorkItemResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@router.patch("/work-items/{work_item_id}", response_model=WorkItemResponse, operation_id="updateOperationWorkItem")
async def update_work_item(
    work_item_id: UUID,
    payload: WorkItemUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> WorkItemResponse:
    _require_admin(current_user)
    current = await session.execute(text("SELECT * FROM operation_work_items WHERE id=:id"), {"id": work_item_id})
    if current.mappings().one_or_none() is None:
        raise ApiError(status_code=404, code="WORK_ITEM_NOT_FOUND", message="Operation work item not found.")
    if payload.assigned_user_id is not None:
        user = await session.execute(text("SELECT 1 FROM users WHERE id=:id AND status='active'"), {"id": payload.assigned_user_id})
        if user.scalar_one_or_none() is None:
            raise ApiError(status_code=404, code="USER_NOT_FOUND", message="Active user not found.")
    state = payload.state.value if payload.state is not None else None
    await session.execute(
        text(
            "UPDATE operation_work_items SET state=COALESCE(:state,state),assigned_user_id=COALESCE(:assigned,assigned_user_id),"
            "resolved_at=CASE WHEN :state IN ('resolved','dismissed') THEN now() WHEN :state IN ('open','in_progress') THEN NULL ELSE resolved_at END,"
            "updated_at=now() WHERE id=:id"
        ),
        {"id": work_item_id, "state": state, "assigned": payload.assigned_user_id},
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM operation_work_items WHERE id=:id"), {"id": work_item_id})
    return WorkItemResponse.model_validate(dict(row.mappings().one()))


@router.post(
    "/corridors/{corridor_id}/health-snapshots",
    response_model=HealthSnapshotResponse,
    status_code=201,
    operation_id="createCorridorHealthSnapshot",
)
async def create_health_snapshot(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    window_days: int = Query(default=14, ge=1, le=90),
) -> HealthSnapshotResponse:
    _require_admin(current_user)
    corridor = await _require_corridor(session, corridor_id)
    since = datetime.now(UTC) - timedelta(days=window_days)
    missing = await session.execute(
        text(
            "SELECT count(*)::int FROM pilot_activation_attestations WHERE corridor_id=:c AND "
            "(state<>'approved' OR (expires_at IS NOT NULL AND expires_at<=now()))"
        ),
        {"c": corridor_id},
    )
    critical = await session.execute(
        text("SELECT count(*)::int FROM pilot_cases WHERE corridor_id=:c AND state IN ('open','in_review') AND severity='critical'"),
        {"c": corridor_id},
    )
    work = await session.execute(
        text("SELECT count(*)::int FROM operation_work_items WHERE corridor_id=:c AND state IN ('open','in_progress')"),
        {"c": corridor_id},
    )
    booking = await session.execute(
        text(
            "SELECT count(*) FILTER (WHERE status='confirmed')::int AS confirmed,"
            "count(*) FILTER (WHERE status='cancelled')::int AS cancelled FROM bookings "
            "WHERE corridor_id=:c AND created_at>=:since"
        ),
        {"c": corridor_id, "since": since},
    )
    booking_row = booking.mappings().one()
    supply = await session.execute(
        text(
            "SELECT ((SELECT count(*) FROM parking_listings l JOIN properties p ON p.id=l.property_id WHERE "
            "l.state='published' AND l.verification_state='approved' AND l.approved_revision=l.verification_revision AND "
            "ST_Y(p.location::geometry) BETWEEN :min_lat AND :max_lat AND ST_X(p.location::geometry) BETWEEN :min_lon AND :max_lon) + "
            "(SELECT count(*) FROM stay_listings s JOIN properties p ON p.id=s.property_id WHERE "
            "s.state='published' AND s.verification_state='approved' AND s.approved_revision=s.verification_revision AND "
            "ST_Y(p.location::geometry) BETWEEN :min_lat AND :max_lat AND ST_X(p.location::geometry) BETWEEN :min_lon AND :max_lon))::int"
        ),
        {
            "min_lat": corridor["min_latitude"],
            "max_lat": corridor["max_latitude"],
            "min_lon": corridor["min_longitude"],
            "max_lon": corridor["max_longitude"],
        },
    )
    missing_count = int(missing.scalar_one())
    critical_count = int(critical.scalar_one())
    work_count = int(work.scalar_one())
    blockers: list[str] = []
    if corridor["state"] != "active":
        blockers.append("corridor_not_active")
    if missing_count:
        blockers.append("activation_attestations_incomplete")
    if critical_count:
        blockers.append("critical_cases_open")
    if work_count:
        blockers.append("operations_queue_open")
    health_state = "blocked" if blockers[:3] else ("watch" if work_count else "healthy")
    snapshot_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO corridor_health_snapshots "
            "(id,corridor_id,window_days,active,missing_attestations,open_critical_cases,open_work_items,"
            "confirmed_bookings,cancelled_bookings,published_supply,health_state,blockers,created_by_user_id) "
            "VALUES (:id,:c,:window,:active,:missing,:critical,:work,:confirmed,:cancelled,:supply,:state,:blockers,:uid)"
        ),
        {
            "id": snapshot_id,
            "c": corridor_id,
            "window": window_days,
            "active": corridor["state"] == "active",
            "missing": missing_count,
            "critical": critical_count,
            "work": work_count,
            "confirmed": int(booking_row["confirmed"]),
            "cancelled": int(booking_row["cancelled"]),
            "supply": int(supply.scalar_one()),
            "state": health_state,
            "blockers": blockers,
            "uid": current_user.id,
        },
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM corridor_health_snapshots WHERE id=:id"), {"id": snapshot_id})
    return HealthSnapshotResponse.model_validate(dict(row.mappings().one()))
