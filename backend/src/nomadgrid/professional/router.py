from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/professional", tags=["professional-hosts"])


class OrganizationRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    INVENTORY = "inventory"
    FINANCE = "finance"
    SUPPORT = "support"
    VIEWER = "viewer"


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    legal_name: str | None = Field(default=None, max_length=200)


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    legal_name: str | None
    owner_user_id: UUID
    state: str
    my_role: OrganizationRole


class OrganizationMemberUpsert(BaseModel):
    user_id: UUID
    role: OrganizationRole


class OrganizationMemberResponse(BaseModel):
    user_id: UUID
    role: OrganizationRole
    state: str
    created_at: datetime


class OrganizationPropertyResponse(BaseModel):
    property_id: UUID
    name: str
    city: str
    region: str
    country_code: str
    property_type: str
    status: str


class CalendarSourceCreate(BaseModel):
    inventory_unit_id: UUID
    name: str = Field(min_length=1, max_length=160)
    source_reference: str | None = Field(default=None, max_length=500)


class CalendarSourceResponse(BaseModel):
    id: UUID
    organization_id: UUID
    inventory_unit_id: UUID
    name: str
    provider: str
    source_reference: str | None
    state: str
    last_imported_at: datetime | None
    last_import_status: str | None
    last_error_code: str | None


class CalendarEventImport(BaseModel):
    external_uid: str = Field(min_length=1, max_length=300)
    starts_at: datetime
    ends_at: datetime
    summary: str | None = Field(default=None, max_length=300)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone offset")
        return value


class CalendarImportRequest(BaseModel):
    events: list[CalendarEventImport] = Field(max_length=5000)
    replace_missing: bool = True


class CalendarImportResponse(BaseModel):
    source_id: UUID
    imported_events: int
    deleted_events: int
    imported_at: datetime


class OrganizationDashboard(BaseModel):
    organization_id: UUID
    property_count: int
    active_inventory_units: int
    future_confirmed_bookings: int
    open_external_calendar_sources: int
    imported_future_blocks: int
    gross_booking_value_by_currency: dict[str, int]
    supplier_net_by_currency: dict[str, int]


class OrganizationNoteCreate(BaseModel):
    subject_type: str = Field(pattern="^(property|booking|inventory|operations)$")
    subject_id: UUID | None = None
    body: str = Field(min_length=1, max_length=4000)


class OrganizationNoteResponse(BaseModel):
    id: UUID
    author_user_id: UUID
    subject_type: str
    subject_id: UUID | None
    body: str
    created_at: datetime


_PERMISSIONS: dict[str, frozenset[OrganizationRole]] = {
    "admin": frozenset({OrganizationRole.OWNER, OrganizationRole.ADMIN}),
    "inventory": frozenset(
        {OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.INVENTORY}
    ),
    "finance": frozenset(
        {OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.FINANCE}
    ),
    "support": frozenset(
        {OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.SUPPORT}
    ),
    "read": frozenset(OrganizationRole),
}


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


async def _organization_access(
    session: SessionDep,
    *,
    organization_id: UUID,
    user_id: UUID,
    permission: str,
) -> tuple[dict[str, object], OrganizationRole]:
    result = await session.execute(
        text(
            "SELECT o.id,o.name,o.legal_name,o.owner_user_id,o.state,m.role,m.state AS member_state "
            "FROM host_organizations o JOIN host_organization_members m ON m.organization_id=o.id "
            "WHERE o.id=:organization_id AND m.user_id=:user_id"
        ),
        {"organization_id": organization_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["member_state"] != "active" or row["state"] != "active":
        raise ApiError(
            status_code=404,
            code="HOST_ORGANIZATION_NOT_FOUND",
            message="Professional-host organization not found.",
        )
    role = OrganizationRole(str(row["role"]))
    allowed = _PERMISSIONS[permission]
    if role not in allowed:
        raise ApiError(
            status_code=403,
            code="HOST_ORGANIZATION_PERMISSION_REQUIRED",
            message=f"Organization {permission} permission required.",
        )
    return dict(row), role


async def _calendar_source_access(
    session: SessionDep,
    *,
    source_id: UUID,
    user_id: UUID,
    permission: str,
) -> tuple[dict[str, object], OrganizationRole]:
    result = await session.execute(
        text(
            "SELECT s.id,s.organization_id,s.inventory_unit_id,s.name,s.provider,s.source_reference,"
            "s.state,s.last_imported_at,s.last_import_status,s.last_error_code "
            "FROM external_calendar_sources s WHERE s.id=:source_id"
        ),
        {"source_id": source_id},
    )
    source = result.mappings().one_or_none()
    if source is None or source["state"] == "archived":
        raise ApiError(
            status_code=404,
            code="CALENDAR_SOURCE_NOT_FOUND",
            message="Calendar source not found.",
        )
    _, role = await _organization_access(
        session,
        organization_id=source["organization_id"],
        user_id=user_id,
        permission=permission,
    )
    return dict(source), role


async def _assert_org_inventory(
    session: SessionDep, *, organization_id: UUID, inventory_unit_id: UUID
) -> None:
    result = await session.execute(
        text(
            "SELECT 1 FROM inventory_units i "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN host_organization_properties hp ON hp.property_id=br.property_id "
            "WHERE i.id=:inventory_id AND hp.organization_id=:organization_id "
            "AND i.status<>'archived'"
        ),
        {"inventory_id": inventory_unit_id, "organization_id": organization_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="ORGANIZATION_INVENTORY_NOT_FOUND",
            message="Inventory unit is not assigned to this organization.",
        )


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=201,
    operation_id="createMyHostOrganization",
)
async def create_organization(
    payload: OrganizationCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OrganizationResponse:
    _require_host(current_user)
    organization_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO host_organizations (id,name,legal_name,owner_user_id,state) "
            "VALUES (:id,:name,:legal_name,:owner_user_id,'active')"
        ),
        {
            "id": organization_id,
            "name": payload.name,
            "legal_name": payload.legal_name,
            "owner_user_id": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="professional.organization_created",
        target_type="host_organization",
        target_id=organization_id,
    )
    await session.commit()
    return OrganizationResponse(
        id=organization_id,
        name=payload.name,
        legal_name=payload.legal_name,
        owner_user_id=current_user.id,
        state="active",
        my_role=OrganizationRole.OWNER,
    )


@router.get(
    "/organizations",
    response_model=list[OrganizationResponse],
    operation_id="listMyHostOrganizations",
)
async def list_organizations(
    session: SessionDep, current_user: CurrentUserDep
) -> list[OrganizationResponse]:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT o.id,o.name,o.legal_name,o.owner_user_id,o.state,m.role "
            "FROM host_organizations o JOIN host_organization_members m ON m.organization_id=o.id "
            "WHERE m.user_id=:user_id AND m.state='active' AND o.state<>'archived' "
            "ORDER BY o.created_at,o.id"
        ),
        {"user_id": current_user.id},
    )
    return [
        OrganizationResponse(
            id=row["id"],
            name=str(row["name"]),
            legal_name=row["legal_name"],
            owner_user_id=row["owner_user_id"],
            state=str(row["state"]),
            my_role=OrganizationRole(str(row["role"])),
        )
        for row in result.mappings().all()
    ]


@router.put(
    "/organizations/{organization_id}/members",
    response_model=OrganizationMemberResponse,
    operation_id="upsertMyHostOrganizationMember",
)
async def upsert_member(
    organization_id: UUID,
    payload: OrganizationMemberUpsert,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OrganizationMemberResponse:
    org, _ = await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="admin",
    )
    if payload.role is OrganizationRole.OWNER:
        raise ApiError(
            status_code=422,
            code="HOST_ORGANIZATION_OWNER_IMMUTABLE",
            message="Organization ownership cannot be delegated through team membership.",
        )
    if payload.user_id == org["owner_user_id"]:
        raise ApiError(
            status_code=409,
            code="HOST_ORGANIZATION_OWNER_ROLE_IMMUTABLE",
            message="The organization owner must retain the owner role.",
        )
    user = await session.execute(
        text("SELECT 1 FROM users WHERE id=:id AND status='active'"), {"id": payload.user_id}
    )
    if user.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="USER_NOT_FOUND", message="Active user not found.")
    await session.execute(
        text(
            "INSERT INTO host_organization_members "
            "(organization_id,user_id,role,state,invited_by_user_id) "
            "VALUES (:organization_id,:user_id,:role,'active',:invited_by) "
            "ON CONFLICT (organization_id,user_id) DO UPDATE SET "
            "role=EXCLUDED.role,state='active',updated_at=now()"
        ),
        {
            "organization_id": organization_id,
            "user_id": payload.user_id,
            "role": payload.role.value,
            "invited_by": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=payload.user_id,
        action="professional.organization_member_upserted",
        target_type="host_organization",
        target_id=organization_id,
        metadata={"role": payload.role.value},
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT user_id,role,state,created_at FROM host_organization_members "
            "WHERE organization_id=:organization_id AND user_id=:user_id"
        ),
        {"organization_id": organization_id, "user_id": payload.user_id},
    )
    return OrganizationMemberResponse.model_validate(dict(result.mappings().one()))


@router.delete(
    "/organizations/{organization_id}/members/{user_id}",
    status_code=204,
    operation_id="disableMyHostOrganizationMember",
)
async def disable_member(
    organization_id: UUID,
    user_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    org, _ = await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="admin",
    )
    if user_id == org["owner_user_id"]:
        raise ApiError(
            status_code=409,
            code="HOST_ORGANIZATION_OWNER_IMMUTABLE",
            message="Organization owner membership cannot be disabled.",
        )
    await session.execute(
        text(
            "UPDATE host_organization_members SET state='disabled',updated_at=now() "
            "WHERE organization_id=:organization_id AND user_id=:user_id"
        ),
        {"organization_id": organization_id, "user_id": user_id},
    )
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/organizations/{organization_id}/properties/{property_id}",
    response_model=OrganizationPropertyResponse,
    status_code=201,
    operation_id="assignMyHostOrganizationProperty",
)
async def assign_property(
    organization_id: UUID,
    property_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OrganizationPropertyResponse:
    org, _ = await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="admin",
    )
    result = await session.execute(
        text(
            "SELECT id,name,city,region,country_code,property_type,status,owner_user_id "
            "FROM properties WHERE id=:property_id AND status<>'archived'"
        ),
        {"property_id": property_id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["owner_user_id"] != org["owner_user_id"]:
        raise ApiError(
            status_code=404,
            code="ORGANIZATION_PROPERTY_NOT_FOUND",
            message="Only properties owned by the organization owner can be assigned.",
        )
    try:
        await session.execute(
            text(
                "INSERT INTO host_organization_properties "
                "(organization_id,property_id,assigned_by_user_id) "
                "VALUES (:organization_id,:property_id,:user_id)"
            ),
            {
                "organization_id": organization_id,
                "property_id": property_id,
                "user_id": current_user.id,
            },
        )
        await session.commit()
    except Exception:
        await session.rollback()
        existing = await session.execute(
            text(
                "SELECT organization_id FROM host_organization_properties WHERE property_id=:property_id"
            ),
            {"property_id": property_id},
        )
        assigned_org = existing.scalar_one_or_none()
        if assigned_org == organization_id:
            pass
        elif assigned_org is not None:
            raise ApiError(
                status_code=409,
                code="PROPERTY_ALREADY_ASSIGNED_TO_ORGANIZATION",
                message="Property is already assigned to another organization.",
            ) from None
        else:
            raise
    return OrganizationPropertyResponse.model_validate(dict(row))


@router.get(
    "/organizations/{organization_id}/properties",
    response_model=list[OrganizationPropertyResponse],
    operation_id="listMyHostOrganizationProperties",
)
async def list_org_properties(
    organization_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[OrganizationPropertyResponse]:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="read",
    )
    result = await session.execute(
        text(
            "SELECT p.id AS property_id,p.name,p.city,p.region,p.country_code,p.property_type,p.status "
            "FROM host_organization_properties hp JOIN properties p ON p.id=hp.property_id "
            "WHERE hp.organization_id=:organization_id ORDER BY p.name,p.id"
        ),
        {"organization_id": organization_id},
    )
    return [OrganizationPropertyResponse.model_validate(dict(row)) for row in result.mappings().all()]


@router.post(
    "/organizations/{organization_id}/calendar-sources",
    response_model=CalendarSourceResponse,
    status_code=201,
    operation_id="createMyHostCalendarSource",
)
async def create_calendar_source(
    organization_id: UUID,
    payload: CalendarSourceCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CalendarSourceResponse:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="inventory",
    )
    await _assert_org_inventory(
        session, organization_id=organization_id, inventory_unit_id=payload.inventory_unit_id
    )
    source_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO external_calendar_sources "
            "(id,organization_id,inventory_unit_id,name,provider,source_reference,state,created_by_user_id) "
            "VALUES (:id,:organization_id,:inventory_unit_id,:name,'ical',:source_reference,'active',:user_id)"
        ),
        {
            "id": source_id,
            "organization_id": organization_id,
            "inventory_unit_id": payload.inventory_unit_id,
            "name": payload.name,
            "source_reference": payload.source_reference,
            "user_id": current_user.id,
        },
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,organization_id,inventory_unit_id,name,provider,source_reference,state,"
            "last_imported_at,last_import_status,last_error_code FROM external_calendar_sources "
            "WHERE id=:id"
        ),
        {"id": source_id},
    )
    return CalendarSourceResponse.model_validate(dict(result.mappings().one()))


@router.put(
    "/calendar-sources/{source_id}/events",
    response_model=CalendarImportResponse,
    operation_id="importMyHostCalendarEvents",
)
async def import_calendar_events(
    source_id: UUID,
    payload: CalendarImportRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CalendarImportResponse:
    source, _ = await _calendar_source_access(
        session, source_id=source_id, user_id=current_user.id, permission="inventory"
    )
    for event in payload.events:
        if event.ends_at <= event.starts_at:
            raise ApiError(
                status_code=422,
                code="CALENDAR_EVENT_PERIOD_INVALID",
                message="Calendar event end must be after start.",
            )
    imported_uids: list[str] = []
    for event in payload.events:
        imported_uids.append(event.external_uid)
        await session.execute(
            text(
                "INSERT INTO external_calendar_events "
                "(id,source_id,external_uid,starts_at,ends_at,summary,imported_at) "
                "VALUES (:id,:source_id,:uid,:starts_at,:ends_at,:summary,now()) "
                "ON CONFLICT (source_id,external_uid) DO UPDATE SET "
                "starts_at=EXCLUDED.starts_at,ends_at=EXCLUDED.ends_at,summary=EXCLUDED.summary,imported_at=now()"
            ),
            {
                "id": uuid4(),
                "source_id": source_id,
                "uid": event.external_uid,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
                "summary": event.summary,
            },
        )
    deleted = 0
    if payload.replace_missing:
        if imported_uids:
            result = await session.execute(
                text(
                    "DELETE FROM external_calendar_events WHERE source_id=:source_id "
                    "AND NOT (external_uid = ANY(:uids))"
                ),
                {"source_id": source_id, "uids": imported_uids},
            )
        else:
            result = await session.execute(
                text("DELETE FROM external_calendar_events WHERE source_id=:source_id"),
                {"source_id": source_id},
            )
        deleted = int(result.rowcount or 0)
    now = datetime.now(UTC)
    await session.execute(
        text(
            "UPDATE external_calendar_sources SET last_imported_at=:now,last_import_status='ok',"
            "last_error_code=NULL,updated_at=now() WHERE id=:source_id"
        ),
        {"now": now, "source_id": source_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="professional.calendar_imported",
        target_type="external_calendar_source",
        target_id=source_id,
        metadata={
            "imported": str(len(payload.events)),
            "deleted": str(deleted),
            "inventory_unit_id": str(source["inventory_unit_id"]),
        },
    )
    await session.commit()
    return CalendarImportResponse(
        source_id=source_id,
        imported_events=len(payload.events),
        deleted_events=deleted,
        imported_at=now,
    )


@router.get(
    "/organizations/{organization_id}/inventory/{inventory_unit_id}/calendar.ics",
    operation_id="exportMyHostInventoryCalendar",
)
async def export_inventory_calendar(
    organization_id: UUID,
    inventory_unit_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="inventory",
    )
    await _assert_org_inventory(
        session, organization_id=organization_id, inventory_unit_id=inventory_unit_id
    )
    result = await session.execute(
        text(
            "SELECT a.id,a.starts_at,a.ends_at,b.status FROM inventory_allocations a "
            "LEFT JOIN bookings b ON b.allocation_id=a.id "
            "WHERE a.inventory_unit_id=:inventory_id AND a.state IN ('active','tentative') "
            "AND a.ends_at>now() ORDER BY a.starts_at,a.id"
        ),
        {"inventory_id": inventory_unit_id},
    )
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NomadGrid//Professional Host Calendar//EN"]
    for row in result.mappings().all():
        starts_at = row["starts_at"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        ends_at = row["ends_at"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:nomadgrid-{row['id']}@calendar",
                f"DTSTART:{starts_at}",
                f"DTEND:{ends_at}",
                "SUMMARY:Reserved",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return Response(
        content="\r\n".join(lines) + "\r\n",
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="inventory-{inventory_unit_id}.ics"'},
    )


@router.get(
    "/organizations/{organization_id}/dashboard",
    response_model=OrganizationDashboard,
    operation_id="getMyHostOrganizationDashboard",
)
async def organization_dashboard(
    organization_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OrganizationDashboard:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="read",
    )
    counts = await session.execute(
        text(
            "SELECT "
            "(SELECT count(*) FROM host_organization_properties WHERE organization_id=:org)::int AS property_count,"
            "(SELECT count(*) FROM inventory_units i JOIN bookable_resources br ON br.id=i.resource_id "
            " JOIN host_organization_properties hp ON hp.property_id=br.property_id "
            " WHERE hp.organization_id=:org AND i.status='active')::int AS active_inventory_units,"
            "(SELECT count(*) FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            " JOIN inventory_units i ON i.id=a.inventory_unit_id JOIN bookable_resources br ON br.id=i.resource_id "
            " JOIN host_organization_properties hp ON hp.property_id=br.property_id "
            " WHERE hp.organization_id=:org AND b.status='confirmed' AND a.ends_at>now())::int AS future_confirmed_bookings,"
            "(SELECT count(*) FROM external_calendar_sources WHERE organization_id=:org AND state='active')::int "
            " AS open_external_calendar_sources,"
            "(SELECT count(*) FROM external_calendar_events e JOIN external_calendar_sources s ON s.id=e.source_id "
            " WHERE s.organization_id=:org AND s.state='active' AND e.ends_at>now())::int AS imported_future_blocks"
        ),
        {"org": organization_id},
    )
    row = counts.mappings().one()
    money = await session.execute(
        text(
            "SELECT bcs.currency,COALESCE(sum(bcs.gross_collected_minor),0)::bigint AS gross,"
            "COALESCE(sum(bcs.supplier_net_minor),0)::bigint AS supplier_net "
            "FROM booking_commercial_snapshots bcs "
            "JOIN bookings b ON b.id=bcs.booking_id "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN host_organization_properties hp ON hp.property_id=br.property_id "
            "WHERE hp.organization_id=:org AND b.status IN ('confirmed','cancelled') "
            "GROUP BY bcs.currency ORDER BY bcs.currency"
        ),
        {"org": organization_id},
    )
    gross: dict[str, int] = {}
    supplier_net: dict[str, int] = {}
    for money_row in money.mappings().all():
        gross[str(money_row["currency"])] = int(money_row["gross"])
        supplier_net[str(money_row["currency"])] = int(money_row["supplier_net"])
    return OrganizationDashboard(
        organization_id=organization_id,
        property_count=int(row["property_count"]),
        active_inventory_units=int(row["active_inventory_units"]),
        future_confirmed_bookings=int(row["future_confirmed_bookings"]),
        open_external_calendar_sources=int(row["open_external_calendar_sources"]),
        imported_future_blocks=int(row["imported_future_blocks"]),
        gross_booking_value_by_currency=gross,
        supplier_net_by_currency=supplier_net,
    )


@router.post(
    "/organizations/{organization_id}/notes",
    response_model=OrganizationNoteResponse,
    status_code=201,
    operation_id="createMyHostOrganizationNote",
)
async def create_note(
    organization_id: UUID,
    payload: OrganizationNoteCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OrganizationNoteResponse:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="support",
    )
    note_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO host_organization_notes "
            "(id,organization_id,author_user_id,subject_type,subject_id,body) "
            "VALUES (:id,:org,:author,:subject_type,:subject_id,:body)"
        ),
        {
            "id": note_id,
            "org": organization_id,
            "author": current_user.id,
            "subject_type": payload.subject_type,
            "subject_id": payload.subject_id,
            "body": payload.body,
        },
    )
    await session.commit()
    return OrganizationNoteResponse(
        id=note_id,
        author_user_id=current_user.id,
        subject_type=payload.subject_type,
        subject_id=payload.subject_id,
        body=payload.body,
        created_at=datetime.now(UTC),
    )


@router.get(
    "/organizations/{organization_id}/notes",
    response_model=list[OrganizationNoteResponse],
    operation_id="listMyHostOrganizationNotes",
)
async def list_notes(
    organization_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[OrganizationNoteResponse]:
    await _organization_access(
        session,
        organization_id=organization_id,
        user_id=current_user.id,
        permission="support",
    )
    result = await session.execute(
        text(
            "SELECT id,author_user_id,subject_type,subject_id,body,created_at "
            "FROM host_organization_notes WHERE organization_id=:org "
            "ORDER BY created_at DESC,id DESC LIMIT 500"
        ),
        {"org": organization_id},
    )
    return [OrganizationNoteResponse.model_validate(dict(row)) for row in result.mappings().all()]
