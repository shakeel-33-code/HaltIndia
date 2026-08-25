from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

me_router = APIRouter(prefix="/v1/me/safety", tags=["safety"])
admin_router = APIRouter(prefix="/v1/admin/safety", tags=["admin-safety"])
public_router = APIRouter(prefix="/v1/safety", tags=["safety-share"])


class IncidentSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentState(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TrustedContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        return value.strip() if value else value

    def model_post_init(self, __context: object) -> None:
        if not self.email and not self.phone:
            raise ValueError("trusted contact requires email or phone")


class TrustedContactResponse(TrustedContactCreate):
    id: UUID
    created_at: datetime
    updated_at: datetime


class CheckinCreate(BaseModel):
    booking_id: UUID
    expected_at: datetime
    grace_minutes: int = Field(default=60, ge=5, le=1440)

    @field_validator("expected_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("expected_at must include a timezone offset")
        return value


class CheckinResponse(BaseModel):
    booking_id: UUID
    traveller_user_id: UUID
    expected_at: datetime
    grace_minutes: int
    state: str
    checked_in_at: datetime | None
    missed_at: datetime | None
    resolved_at: datetime | None


class LocationReportCreate(BaseModel):
    booking_id: UUID | None = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: int | None = Field(default=None, ge=0, le=100000)
    shareable: bool = False
    reported_at: datetime

    @field_validator("reported_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("reported_at must include a timezone offset")
        return value


class LocationReportResponse(BaseModel):
    id: UUID
    booking_id: UUID | None
    latitude: float
    longitude: float
    accuracy_m: int | None
    shareable: bool
    reported_at: datetime


class ShareLinkCreate(BaseModel):
    booking_id: UUID
    trusted_contact_id: UUID
    expires_in_hours: int = Field(default=24, ge=1, le=168)


class ShareLinkResponse(BaseModel):
    id: UUID
    token: str
    expires_at: datetime


class SafetyShareView(BaseModel):
    booking_id: UUID
    booking_status: str
    resource_type: str
    resource_title: str
    starts_at: datetime
    ends_at: datetime
    checkin_state: str | None
    expected_checkin_at: datetime | None
    latest_location_latitude: float | None
    latest_location_longitude: float | None
    latest_location_reported_at: datetime | None


class IncidentCreate(BaseModel):
    booking_id: UUID | None = None
    trip_id: UUID | None = None
    category: str = Field(pattern="^(missed_checkin|arrival_failure|harassment|medical|vehicle|property|route|other)$")
    severity: IncidentSeverity
    summary: str = Field(min_length=3, max_length=240)
    details: str | None = Field(default=None, max_length=10000)


class IncidentResponse(BaseModel):
    id: UUID
    corridor_id: UUID | None
    booking_id: UUID | None
    trip_id: UUID | None
    reporter_user_id: UUID
    category: str
    severity: IncidentSeverity
    state: IncidentState
    summary: str
    details: str | None
    assigned_user_id: UUID | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class IncidentUpdate(BaseModel):
    state: IncidentState | None = None
    assigned_user_id: UUID | None = None
    note: str | None = Field(default=None, max_length=2000)


class IncidentEventResponse(BaseModel):
    id: UUID
    actor_user_id: UUID
    action: str
    note: str | None
    created_at: datetime


class EmergencyContactUpsert(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=120)
    service: str = Field(pattern="^(general|police|ambulance|fire|roadside)$")
    contact_value: str = Field(min_length=1, max_length=120)
    source_ref: str = Field(min_length=3, max_length=500)
    expires_at: datetime | None = None


class EmergencyContactResponse(EmergencyContactUpsert):
    id: UUID
    reviewed_at: datetime


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles and UserRole.MODERATOR not in user.roles:
        raise ApiError(status_code=403, code="SAFETY_STAFF_REQUIRED", message="Safety staff role required.")


async def _traveller_booking(session: SessionDep, booking_id: UUID, user_id: UUID) -> dict[str, object]:
    result = await session.execute(
        text(
            "SELECT b.id,b.status,b.corridor_id,a.starts_at,a.ends_at,br.resource_type,"
            "COALESCE(pl.title,sl.title) AS resource_title "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "LEFT JOIN parking_listings pl ON br.resource_type='parking' AND pl.id=br.id "
            "LEFT JOIN stay_listings sl ON br.resource_type='stay' AND sl.id=br.id "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id"
        ),
        {"booking_id": booking_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    return dict(row)


async def _trip_owned(session: SessionDep, trip_id: UUID, user_id: UUID) -> None:
    result = await session.execute(
        text("SELECT 1 FROM journey_trips WHERE id=:id AND owner_user_id=:uid"),
        {"id": trip_id, "uid": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="TRIP_NOT_FOUND", message="Trip not found.")


@me_router.post("/trusted-contacts", response_model=TrustedContactResponse, status_code=201, operation_id="createMyTrustedContact")
async def create_trusted_contact(
    payload: TrustedContactCreate, session: SessionDep, current_user: CurrentUserDep
) -> TrustedContactResponse:
    contact_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO traveller_trusted_contacts (id,user_id,name,email,phone) "
            "VALUES (:id,:uid,:name,:email,:phone)"
        ),
        {"id": contact_id, "uid": current_user.id, **payload.model_dump()},
    )
    await session.commit()
    row = await session.execute(
        text("SELECT id,name,email,phone,created_at,updated_at FROM traveller_trusted_contacts WHERE id=:id"),
        {"id": contact_id},
    )
    return TrustedContactResponse.model_validate(dict(row.mappings().one()))


@me_router.get("/trusted-contacts", response_model=list[TrustedContactResponse], operation_id="listMyTrustedContacts")
async def list_trusted_contacts(session: SessionDep, current_user: CurrentUserDep) -> list[TrustedContactResponse]:
    rows = await session.execute(
        text(
            "SELECT id,name,email,phone,created_at,updated_at FROM traveller_trusted_contacts "
            "WHERE user_id=:uid ORDER BY created_at,id"
        ),
        {"uid": current_user.id},
    )
    return [TrustedContactResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@me_router.delete("/trusted-contacts/{contact_id}", status_code=204, operation_id="deleteMyTrustedContact")
async def delete_trusted_contact(
    contact_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    result = await session.execute(
        text("DELETE FROM traveller_trusted_contacts WHERE id=:id AND user_id=:uid RETURNING id"),
        {"id": contact_id, "uid": current_user.id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="TRUSTED_CONTACT_NOT_FOUND", message="Trusted contact not found.")
    await session.commit()
    return Response(status_code=204)


@me_router.put("/checkins", response_model=CheckinResponse, operation_id="scheduleMyBookingCheckin")
async def schedule_checkin(
    payload: CheckinCreate, session: SessionDep, current_user: CurrentUserDep
) -> CheckinResponse:
    booking = await _traveller_booking(session, payload.booking_id, current_user.id)
    if booking["status"] != "confirmed":
        raise ApiError(status_code=409, code="BOOKING_NOT_CONFIRMED", message="Check-in requires a confirmed booking.")
    if payload.expected_at < booking["starts_at"] - timedelta(hours=12) or payload.expected_at > booking["ends_at"]:
        raise ApiError(status_code=422, code="CHECKIN_TIME_OUTSIDE_BOOKING", message="Expected check-in must align with the booking period.")
    await session.execute(
        text(
            "INSERT INTO booking_checkins (booking_id,traveller_user_id,expected_at,grace_minutes,state) "
            "VALUES (:booking,:uid,:expected,:grace,'expected') ON CONFLICT (booking_id) DO UPDATE SET "
            "expected_at=EXCLUDED.expected_at,grace_minutes=EXCLUDED.grace_minutes,state='expected',"
            "checked_in_at=NULL,missed_at=NULL,resolved_at=NULL,updated_at=now()"
        ),
        {"booking": payload.booking_id, "uid": current_user.id, "expected": payload.expected_at, "grace": payload.grace_minutes},
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM booking_checkins WHERE booking_id=:id"), {"id": payload.booking_id})
    return CheckinResponse.model_validate(dict(row.mappings().one()))


@me_router.post("/checkins/{booking_id}/confirm", response_model=CheckinResponse, operation_id="confirmMyBookingCheckin")
async def confirm_checkin(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> CheckinResponse:
    await _traveller_booking(session, booking_id, current_user.id)
    result = await session.execute(
        text(
            "UPDATE booking_checkins SET state='checked_in',checked_in_at=now(),updated_at=now() "
            "WHERE booking_id=:booking AND traveller_user_id=:uid AND state IN ('expected','missed') RETURNING *"
        ),
        {"booking": booking_id, "uid": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CHECKIN_NOT_FOUND", message="Open check-in expectation not found.")
    await session.commit()
    return CheckinResponse.model_validate(dict(row))


@me_router.post("/location-reports", response_model=LocationReportResponse, status_code=201, operation_id="createMySafetyLocationReport")
async def create_location_report(
    payload: LocationReportCreate, session: SessionDep, current_user: CurrentUserDep
) -> LocationReportResponse:
    if payload.booking_id is not None:
        await _traveller_booking(session, payload.booking_id, current_user.id)
    report_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO traveller_location_reports "
            "(id,user_id,booking_id,location,accuracy_m,shareable,reported_at) VALUES "
            "(:id,:uid,:booking,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography,:accuracy,:shareable,:reported)"
        ),
        {
            "id": report_id,
            "uid": current_user.id,
            "booking": payload.booking_id,
            "lon": payload.longitude,
            "lat": payload.latitude,
            "accuracy": payload.accuracy_m,
            "shareable": payload.shareable,
            "reported": payload.reported_at,
        },
    )
    await session.commit()
    return LocationReportResponse(
        id=report_id,
        booking_id=payload.booking_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_m=payload.accuracy_m,
        shareable=payload.shareable,
        reported_at=payload.reported_at,
    )


@me_router.post("/share-links", response_model=ShareLinkResponse, status_code=201, operation_id="createMySafetyShareLink")
async def create_share_link(
    payload: ShareLinkCreate, session: SessionDep, current_user: CurrentUserDep
) -> ShareLinkResponse:
    await _traveller_booking(session, payload.booking_id, current_user.id)
    contact = await session.execute(
        text("SELECT 1 FROM traveller_trusted_contacts WHERE id=:id AND user_id=:uid"),
        {"id": payload.trusted_contact_id, "uid": current_user.id},
    )
    if contact.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="TRUSTED_CONTACT_NOT_FOUND", message="Trusted contact not found.")
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    link_id = uuid4()
    expires = datetime.now(UTC) + timedelta(hours=payload.expires_in_hours)
    await session.execute(
        text(
            "INSERT INTO safety_share_links (id,user_id,booking_id,trusted_contact_id,token_sha256,expires_at) "
            "VALUES (:id,:uid,:booking,:contact,:hash,:expires)"
        ),
        {"id": link_id, "uid": current_user.id, "booking": payload.booking_id, "contact": payload.trusted_contact_id, "hash": token_hash, "expires": expires},
    )
    await session.commit()
    return ShareLinkResponse(id=link_id, token=raw_token, expires_at=expires)


@me_router.delete("/share-links/{link_id}", status_code=204, operation_id="revokeMySafetyShareLink")
async def revoke_share_link(link_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> Response:
    result = await session.execute(
        text("UPDATE safety_share_links SET revoked_at=now() WHERE id=:id AND user_id=:uid AND revoked_at IS NULL RETURNING id"),
        {"id": link_id, "uid": current_user.id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="SAFETY_SHARE_LINK_NOT_FOUND", message="Active safety share link not found.")
    await session.commit()
    return Response(status_code=204)


@public_router.get("/share/{token}", response_model=SafetyShareView, operation_id="getSafetyShareView")
async def get_share_view(token: str, session: SessionDep) -> SafetyShareView:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    link = await session.execute(
        text(
            "SELECT l.booking_id,l.user_id,b.status,a.starts_at,a.ends_at,br.resource_type,"
            "COALESCE(pl.title,sl.title) AS resource_title FROM safety_share_links l "
            "JOIN bookings b ON b.id=l.booking_id JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id JOIN bookable_resources br ON br.id=i.resource_id "
            "LEFT JOIN parking_listings pl ON br.resource_type='parking' AND pl.id=br.id "
            "LEFT JOIN stay_listings sl ON br.resource_type='stay' AND sl.id=br.id "
            "WHERE l.token_sha256=:hash AND l.revoked_at IS NULL AND l.expires_at>now()"
        ),
        {"hash": token_hash},
    )
    row = link.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="SAFETY_SHARE_LINK_INVALID", message="Safety share link is invalid or expired.")
    checkin = await session.execute(
        text("SELECT state,expected_at FROM booking_checkins WHERE booking_id=:booking"),
        {"booking": row["booking_id"]},
    )
    checkin_row = checkin.mappings().one_or_none()
    location = await session.execute(
        text(
            "SELECT round(ST_Y(location::geometry)::numeric,4)::float8 AS latitude,"
            "round(ST_X(location::geometry)::numeric,4)::float8 AS longitude,reported_at "
            "FROM traveller_location_reports WHERE user_id=:uid AND booking_id=:booking AND shareable=true "
            "ORDER BY reported_at DESC,id DESC LIMIT 1"
        ),
        {"uid": row["user_id"], "booking": row["booking_id"]},
    )
    location_row = location.mappings().one_or_none()
    return SafetyShareView(
        booking_id=row["booking_id"],
        booking_status=str(row["status"]),
        resource_type=str(row["resource_type"]),
        resource_title=str(row["resource_title"]),
        starts_at=row["starts_at"],
        ends_at=row["ends_at"],
        checkin_state=str(checkin_row["state"]) if checkin_row else None,
        expected_checkin_at=checkin_row["expected_at"] if checkin_row else None,
        latest_location_latitude=location_row["latitude"] if location_row else None,
        latest_location_longitude=location_row["longitude"] if location_row else None,
        latest_location_reported_at=location_row["reported_at"] if location_row else None,
    )


@me_router.post("/incidents", response_model=IncidentResponse, status_code=201, operation_id="createMySafetyIncident")
async def create_incident(
    payload: IncidentCreate, session: SessionDep, current_user: CurrentUserDep
) -> IncidentResponse:
    corridor_id: UUID | None = None
    if payload.booking_id is not None:
        booking = await _traveller_booking(session, payload.booking_id, current_user.id)
        corridor_id = booking["corridor_id"] if isinstance(booking["corridor_id"], UUID) else None
    if payload.trip_id is not None:
        await _trip_owned(session, payload.trip_id, current_user.id)
    if payload.booking_id is None and payload.trip_id is None:
        raise ApiError(status_code=422, code="INCIDENT_CONTEXT_REQUIRED", message="Safety incident requires a booking or trip context.")
    incident_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO safety_incidents "
            "(id,corridor_id,booking_id,trip_id,reporter_user_id,category,severity,state,summary,details) "
            "VALUES (:id,:corridor,:booking,:trip,:reporter,:category,:severity,'open',:summary,:details)"
        ),
        {
            "id": incident_id,
            "corridor": corridor_id,
            "booking": payload.booking_id,
            "trip": payload.trip_id,
            "reporter": current_user.id,
            "category": payload.category,
            "severity": payload.severity.value,
            "summary": payload.summary,
            "details": payload.details,
        },
    )
    await session.execute(
        text("INSERT INTO safety_incident_events (id,incident_id,actor_user_id,action,note) VALUES (:id,:incident,:actor,'created',NULL)"),
        {"id": uuid4(), "incident": incident_id, "actor": current_user.id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="safety.incident_created",
        target_type="safety_incident",
        target_id=incident_id,
        metadata={"severity": payload.severity.value, "category": payload.category},
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM safety_incidents WHERE id=:id"), {"id": incident_id})
    return IncidentResponse.model_validate(dict(row.mappings().one()))


@admin_router.post("/scan-missed-checkins", operation_id="scanMissedSafetyCheckins")
async def scan_missed_checkins(session: SessionDep, current_user: CurrentUserDep) -> dict[str, int]:
    _require_admin(current_user)
    due = await session.execute(
        text(
            "SELECT c.booking_id,c.traveller_user_id,b.corridor_id FROM booking_checkins c "
            "JOIN bookings b ON b.id=c.booking_id WHERE c.state='expected' "
            "AND c.expected_at + make_interval(mins=>c.grace_minutes) <= now()"
        )
    )
    created = 0
    for row in due.mappings().all():
        incident_id = uuid4()
        await session.execute(
            text("UPDATE booking_checkins SET state='missed',missed_at=now(),updated_at=now() WHERE booking_id=:booking AND state='expected'"),
            {"booking": row["booking_id"]},
        )
        existing = await session.execute(
            text("SELECT id FROM safety_incidents WHERE booking_id=:booking AND category='missed_checkin' AND state IN ('open','acknowledged','escalated') LIMIT 1"),
            {"booking": row["booking_id"]},
        )
        if existing.scalar_one_or_none() is not None:
            continue
        await session.execute(
            text(
                "INSERT INTO safety_incidents (id,corridor_id,booking_id,reporter_user_id,category,severity,state,summary) "
                "VALUES (:id,:corridor,:booking,:reporter,'missed_checkin','high','open','Traveller missed scheduled check-in')"
            ),
            {"id": incident_id, "corridor": row["corridor_id"], "booking": row["booking_id"], "reporter": row["traveller_user_id"]},
        )
        await session.execute(
            text("INSERT INTO safety_incident_events (id,incident_id,actor_user_id,action,note) VALUES (:id,:incident,:actor,'automatic_missed_checkin',NULL)"),
            {"id": uuid4(), "incident": incident_id, "actor": current_user.id},
        )
        created += 1
    await session.commit()
    return {"created_incidents": created}


@admin_router.get("/incidents", response_model=list[IncidentResponse], operation_id="listSafetyIncidents")
async def list_incidents(
    session: SessionDep,
    current_user: CurrentUserDep,
    corridor_id: UUID | None = Query(default=None),
    state: IncidentState | None = Query(default=None),
) -> list[IncidentResponse]:
    _require_admin(current_user)
    clauses: list[str] = []
    params: dict[str, object] = {}
    if corridor_id is not None:
        clauses.append("corridor_id=:corridor")
        params["corridor"] = corridor_id
    if state is not None:
        clauses.append("state=:state")
        params["state"] = state.value
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = await session.execute(
        text("SELECT * FROM safety_incidents" + where + " ORDER BY created_at DESC,id DESC LIMIT 1000"),
        params,
    )
    return [IncidentResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@admin_router.patch("/incidents/{incident_id}", response_model=IncidentResponse, operation_id="updateSafetyIncident")
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> IncidentResponse:
    _require_admin(current_user)
    existing = await session.execute(text("SELECT * FROM safety_incidents WHERE id=:id"), {"id": incident_id})
    if existing.mappings().one_or_none() is None:
        raise ApiError(status_code=404, code="SAFETY_INCIDENT_NOT_FOUND", message="Safety incident not found.")
    if payload.assigned_user_id is not None:
        user = await session.execute(text("SELECT 1 FROM users WHERE id=:id AND status='active'"), {"id": payload.assigned_user_id})
        if user.scalar_one_or_none() is None:
            raise ApiError(status_code=404, code="USER_NOT_FOUND", message="Active assignee not found.")
    state = payload.state.value if payload.state else None
    await session.execute(
        text(
            "UPDATE safety_incidents SET state=COALESCE(:state,state),assigned_user_id=COALESCE(:assigned,assigned_user_id),"
            "resolved_at=CASE WHEN :state IN ('resolved','closed') THEN now() WHEN :state IN ('open','acknowledged','escalated') THEN NULL ELSE resolved_at END,"
            "updated_at=now() WHERE id=:id"
        ),
        {"state": state, "assigned": payload.assigned_user_id, "id": incident_id},
    )
    await session.execute(
        text("INSERT INTO safety_incident_events (id,incident_id,actor_user_id,action,note) VALUES (:id,:incident,:actor,:action,:note)"),
        {"id": uuid4(), "incident": incident_id, "actor": current_user.id, "action": state or "assignment_updated", "note": payload.note},
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM safety_incidents WHERE id=:id"), {"id": incident_id})
    return IncidentResponse.model_validate(dict(row.mappings().one()))


@admin_router.get("/incidents/{incident_id}/events", response_model=list[IncidentEventResponse], operation_id="listSafetyIncidentEvents")
async def list_incident_events(
    incident_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[IncidentEventResponse]:
    _require_admin(current_user)
    rows = await session.execute(
        text("SELECT id,actor_user_id,action,note,created_at FROM safety_incident_events WHERE incident_id=:id ORDER BY created_at,id"),
        {"id": incident_id},
    )
    return [IncidentEventResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@admin_router.put("/emergency-contacts", response_model=EmergencyContactResponse, operation_id="upsertRegionalEmergencyContact")
async def upsert_emergency_contact(
    payload: EmergencyContactUpsert, session: SessionDep, current_user: CurrentUserDep
) -> EmergencyContactResponse:
    _require_admin(current_user)
    contact_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO regional_emergency_contacts "
            "(id,country_code,region,service,contact_value,source_ref,reviewed_by_user_id,expires_at) "
            "VALUES (:id,upper(:country),:region,:service,:value,:source,:reviewer,:expires) "
            "ON CONFLICT (country_code,region,service) DO UPDATE SET contact_value=EXCLUDED.contact_value,"
            "source_ref=EXCLUDED.source_ref,reviewed_by_user_id=EXCLUDED.reviewed_by_user_id,reviewed_at=now(),expires_at=EXCLUDED.expires_at "
            "RETURNING id,country_code,region,service,contact_value,source_ref,expires_at,reviewed_at"
        ),
        {
            "id": contact_id,
            "country": payload.country_code,
            "region": payload.region,
            "service": payload.service,
            "value": payload.contact_value,
            "source": payload.source_ref,
            "reviewer": current_user.id,
            "expires": payload.expires_at,
        },
    )
    await session.commit()
    return EmergencyContactResponse.model_validate(dict(result.mappings().one()))


@public_router.get("/emergency-contacts", response_model=list[EmergencyContactResponse], operation_id="listRegionalEmergencyContacts")
async def list_emergency_contacts(
    session: SessionDep,
    country_code: str = Query(min_length=2, max_length=2),
    region: str | None = Query(default=None, max_length=120),
) -> list[EmergencyContactResponse]:
    rows = await session.execute(
        text(
            "SELECT id,country_code,region,service,contact_value,source_ref,expires_at,reviewed_at "
            "FROM regional_emergency_contacts WHERE country_code=upper(:country) "
            "AND (region IS NULL OR region=:region) AND (expires_at IS NULL OR expires_at>now()) "
            "ORDER BY region NULLS LAST,service"
        ),
        {"country": country_code, "region": region},
    )
    return [EmergencyContactResponse.model_validate(dict(row)) for row in rows.mappings().all()]
