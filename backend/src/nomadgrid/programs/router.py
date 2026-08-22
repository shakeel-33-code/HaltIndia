from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.notifications.outbox import enqueue_outbox_event
from nomadgrid.payments.dependencies import PaymentProviderDep
from nomadgrid.payments.provider import PaymentProvider, PaymentProviderError
from nomadgrid.payments.service import provider_error
from nomadgrid.programs.types import (
    CheckoutVerification,
    DepartureCreate,
    DepartureResponse,
    IncidentCreate,
    IncidentResolution,
    IncidentResponse,
    LeadCreate,
    LeadResponse,
    LeadStateUpdate,
    OperatorProfileResponse,
    OperatorProfileUpsert,
    OperatorReview,
    OperatorSuspend,
    PartnerSummaryResponse,
    ProgramBookingCreate,
    ProgramBookingResponse,
    ProgramBookingStatus,
    ProgramCancellationResponse,
    ProgramCommerceMode,
    ProgramCreate,
    ProgramPaymentOrderResponse,
    ProgramResponse,
    ProgramReview,
    ProgramUpdate,
    ReferralCreate,
    ReferralResponse,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/programs", tags=["programs"])
me_router = APIRouter(prefix="/v1/me", tags=["programs"])
admin_router = APIRouter(prefix="/v1/admin", tags=["admin-programs"])

_PAYMENT_WINDOW_MINUTES = 30
_MAX_PUBLIC_RADIUS_KM = 250.0


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not current_user.roles.intersection({UserRole.MODERATOR, UserRole.ADMIN}):
        raise ApiError(
            status_code=403,
            code="PROGRAM_REVIEW_REQUIRED",
            message="Moderator or admin role required.",
        )


def _require_operator_role(current_user: CurrentUserDep) -> None:
    if UserRole.OPERATOR not in current_user.roles:
        raise ApiError(
            status_code=403,
            code="OPERATOR_ROLE_REQUIRED",
            message="An approved operator capability is required.",
        )


def _operator_response(row: dict[str, Any]) -> OperatorProfileResponse:
    return OperatorProfileResponse(
        user_id=row["user_id"],
        business_name=row["business_name"],
        legal_name=row["legal_name"],
        registration_number=row["registration_number"],
        license_reference=row["license_reference"],
        insurance_reference=row["insurance_reference"],
        insurance_expires_on=row["insurance_expires_on"],
        website_url=row["website_url"],
        verification_state=row["verification_state"],
        verification_revision=row["verification_revision"],
        approved_revision=row["approved_revision"],
        reviewed_at=row["reviewed_at"],
        rejection_reason=row["rejection_reason"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def _load_operator_profile(
    session: SessionDep,
    user_id: UUID,
    *,
    for_update: bool = False,
) -> dict[str, Any]:
    suffix = " FOR UPDATE" if for_update else ""
    result = await session.execute(
        text(
            "SELECT user_id,business_name,legal_name,registration_number,"
            "license_reference,insurance_reference,insurance_expires_on,website_url,"
            "verification_state,verification_revision,approved_revision,reviewed_at,"
            "rejection_reason,created_at,updated_at FROM operator_profiles "
            "WHERE user_id=:user_id" + suffix
        ),
        {"user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="OPERATOR_PROFILE_NOT_FOUND",
            message="Operator profile not found.",
        )
    return dict(row)


async def _require_current_operator(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, Any]:
    _require_operator_role(current_user)
    row = await _load_operator_profile(session, current_user.id)
    if (
        row["verification_state"] != "approved"
        or row["approved_revision"] != row["verification_revision"]
    ):
        raise ApiError(
            status_code=403,
            code="OPERATOR_VERIFICATION_REQUIRED",
            message="Current operator verification is required.",
        )
    return row


def _responsibility(mode: ProgramCommerceMode | str) -> tuple[str, str]:
    value = mode.value if isinstance(mode, ProgramCommerceMode) else str(mode)
    if value == ProgramCommerceMode.LEAD.value:
        return "operator", "operator"
    if value == ProgramCommerceMode.AFFILIATE.value:
        return "affiliate_partner", "affiliate_partner"
    return "nomadgrid", "nomadgrid"


def _program_response(row: dict[str, Any]) -> ProgramResponse:
    return ProgramResponse(
        id=row["id"],
        operator_user_id=row["operator_user_id"],
        operator_business_name=row["operator_business_name"],
        slug=row["slug"],
        title=row["title"],
        summary=row["summary"],
        description=row["description"],
        category=row["category"],
        commerce_mode=row["commerce_mode"],
        payment_control=row["payment_control"],
        refund_responsibility=row["refund_responsibility"],
        primary_latitude=float(row["primary_latitude"]),
        primary_longitude=float(row["primary_longitude"]),
        route_context=row["route_context"],
        duration_minutes=row["duration_minutes"],
        minimum_age=row["minimum_age"],
        maximum_party_size=row["maximum_party_size"],
        state=row["state"],
        verification_revision=row["verification_revision"],
        approved_revision=row["approved_revision"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def _load_program(
    session: SessionDep,
    program_id: UUID,
    *,
    operator_user_id: UUID | None = None,
    public_only: bool = False,
    for_update: bool = False,
) -> dict[str, Any]:
    where = ["p.id=:program_id"]
    params: dict[str, object] = {"program_id": program_id}
    if operator_user_id is not None:
        where.append("p.operator_user_id=:operator_user_id")
        params["operator_user_id"] = operator_user_id
    if public_only:
        where.extend(
            [
                "p.state='published'",
                "op.verification_state='approved'",
                "op.approved_revision=op.verification_revision",
            ]
        )
    suffix = " FOR UPDATE OF p" if for_update else ""
    result = await session.execute(
        text(
            "SELECT p.id,p.operator_user_id,op.business_name AS operator_business_name,"
            "p.slug,p.title,p.summary,p.description,p.category,p.commerce_mode,"
            "p.payment_control,p.refund_responsibility,"
            "ST_Y(p.primary_location::geometry)::float8 AS primary_latitude,"
            "ST_X(p.primary_location::geometry)::float8 AS primary_longitude,"
            "p.route_context,p.duration_minutes,p.minimum_age,p.maximum_party_size,"
            "p.external_booking_url,p.free_cancellation_hours_before,"
            "p.refund_percent_after_cutoff,p.state,p.verification_revision,"
            "p.approved_revision,p.created_at,p.updated_at "
            "FROM travel_programs p JOIN operator_profiles op "
            "ON op.user_id=p.operator_user_id WHERE " + " AND ".join(where) + suffix
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_NOT_FOUND",
            message="Travel program not found.",
        )
    return dict(row)


def _program_snapshot(row: dict[str, Any]) -> str:
    keys = (
        "slug",
        "title",
        "summary",
        "description",
        "category",
        "commerce_mode",
        "payment_control",
        "refund_responsibility",
        "primary_latitude",
        "primary_longitude",
        "route_context",
        "duration_minutes",
        "minimum_age",
        "maximum_party_size",
        "external_booking_url",
        "free_cancellation_hours_before",
        "refund_percent_after_cutoff",
    )
    snapshot = {key: row.get(key) for key in keys}
    return json.dumps(snapshot, separators=(",", ":"), default=str)


async def _insert_program_revision(
    session: SessionDep,
    *,
    program: dict[str, Any],
    created_by_user_id: UUID,
) -> None:
    await session.execute(
        text(
            "INSERT INTO travel_program_revisions "
            "(id,program_id,revision_no,created_by_user_id,snapshot) "
            "VALUES (:id,:program_id,:revision,:user_id,CAST(:snapshot AS jsonb))"
        ),
        {
            "id": uuid4(),
            "program_id": program["id"],
            "revision": program["verification_revision"],
            "user_id": created_by_user_id,
            "snapshot": _program_snapshot(program),
        },
    )


async def _reserved_participants(session: SessionDep, departure_id: UUID) -> int:
    result = await session.execute(
        text(
            "SELECT COALESCE(SUM(participant_count),0) FROM travel_program_bookings "
            "WHERE departure_id=:departure_id AND ("
            "status IN ('confirmed','cancellation_pending') OR "
            "(status='pending_payment' AND payment_expires_at>now()))"
        ),
        {"departure_id": departure_id},
    )
    return int(result.scalar_one())


def _departure_response(row: dict[str, Any], reserved: int) -> DepartureResponse:
    capacity = int(row["capacity"])
    return DepartureResponse(
        id=row["id"],
        program_id=row["program_id"],
        starts_at=row["starts_at"],
        ends_at=row["ends_at"],
        capacity=capacity,
        reserved_participants=reserved,
        available_participants=max(0, capacity - reserved),
        unit_price_minor=row["unit_price_minor"],
        currency=row["currency"],
        status=row["status"],
    )


async def _load_booking(
    session: SessionDep,
    booking_id: UUID,
    traveller_user_id: UUID,
    *,
    for_update: bool = False,
) -> dict[str, Any]:
    suffix = " FOR UPDATE" if for_update else ""
    result = await session.execute(
        text(
            "SELECT id,program_id,departure_id,traveller_user_id,participant_count,"
            "status,currency,unit_price_minor,total_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "payment_expires_at,confirmed_at,cancelled_at,created_at "
            "FROM travel_program_bookings WHERE id=:id "
            "AND traveller_user_id=:traveller_user_id" + suffix
        ),
        {"id": booking_id, "traveller_user_id": traveller_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_BOOKING_NOT_FOUND",
            message="Program booking not found.",
        )
    return dict(row)


def _booking_response(row: dict[str, Any]) -> ProgramBookingResponse:
    return ProgramBookingResponse.model_validate(row)


def _payment_order_response(
    row: dict[str, Any],
    provider: PaymentProvider,
) -> ProgramPaymentOrderResponse:
    return ProgramPaymentOrderResponse(
        id=row["id"],
        program_booking_id=row["program_booking_id"],
        provider=row["provider"],
        provider_order_id=row["provider_order_id"],
        amount_minor=row["amount_minor"],
        currency=row["currency"],
        status=row["status"],
        checkout_key_id=provider.checkout_key_id,
    )


async def _load_program_payment_order(
    session: SessionDep,
    payment_order_id: UUID,
    traveller_user_id: UUID,
) -> dict[str, Any]:
    result = await session.execute(
        text(
            "SELECT id,program_booking_id,traveller_user_id,provider,"
            "provider_order_id,amount_minor,currency,status,idempotency_key "
            "FROM travel_program_payment_orders WHERE id=:id "
            "AND traveller_user_id=:traveller_user_id"
        ),
        {"id": payment_order_id, "traveller_user_id": traveller_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_PAYMENT_ORDER_NOT_FOUND",
            message="Program payment order not found.",
        )
    return dict(row)


@me_router.put(
    "/operator-profile",
    response_model=OperatorProfileResponse,
    operation_id="upsertMyOperatorProfile",
)
async def upsert_operator_profile(
    payload: OperatorProfileUpsert,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OperatorProfileResponse:
    existing_result = await session.execute(
        text(
            "SELECT verification_revision FROM operator_profiles WHERE user_id=:user_id FOR UPDATE"
        ),
        {"user_id": current_user.id},
    )
    existing = existing_result.mappings().one_or_none()
    values = payload.model_dump(mode="json")
    website_url = str(payload.website_url) if payload.website_url is not None else None
    if existing is None:
        await session.execute(
            text(
                "INSERT INTO operator_profiles "
                "(user_id,business_name,legal_name,registration_number,"
                "license_reference,insurance_reference,insurance_expires_on,website_url) "
                "VALUES (:user_id,:business_name,:legal_name,:registration_number,"
                ":license_reference,:insurance_reference,:insurance_expires_on,:website_url)"
            ),
            {
                **values,
                "user_id": current_user.id,
                "website_url": website_url,
            },
        )
    else:
        await session.execute(
            text(
                "UPDATE operator_profiles SET business_name=:business_name,"
                "legal_name=:legal_name,registration_number=:registration_number,"
                "license_reference=:license_reference,"
                "insurance_reference=:insurance_reference,"
                "insurance_expires_on=:insurance_expires_on,website_url=:website_url,"
                "verification_state='draft',verification_revision=verification_revision+1,"
                "approved_revision=NULL,reviewed_by_user_id=NULL,reviewed_at=NULL,"
                "rejection_reason=NULL,updated_at=now() WHERE user_id=:user_id"
            ),
            {
                **values,
                "user_id": current_user.id,
                "website_url": website_url,
            },
        )
        await session.execute(
            text(
                "UPDATE operator_verification_cases SET state='superseded' "
                "WHERE operator_user_id=:user_id AND state='pending'"
            ),
            {"user_id": current_user.id},
        )
        await session.execute(
            text("DELETE FROM user_roles WHERE user_id=:user_id AND role='operator'"),
            {"user_id": current_user.id},
        )
        await session.execute(
            text(
                "UPDATE travel_programs SET state='paused',updated_at=now() "
                "WHERE operator_user_id=:user_id AND state='published'"
            ),
            {"user_id": current_user.id},
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="operator.profile_updated",
        target_type="operator_profile",
        target_id=current_user.id,
    )
    await session.commit()
    return _operator_response(await _load_operator_profile(session, current_user.id))


@me_router.get(
    "/operator-profile",
    response_model=OperatorProfileResponse,
    operation_id="getMyOperatorProfile",
)
async def get_operator_profile(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OperatorProfileResponse:
    return _operator_response(await _load_operator_profile(session, current_user.id))


@me_router.post(
    "/operator-profile/submit",
    response_model=OperatorProfileResponse,
    operation_id="submitMyOperatorProfile",
)
async def submit_operator_profile(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OperatorProfileResponse:
    row = await _load_operator_profile(session, current_user.id, for_update=True)
    if row["verification_state"] == "pending":
        return _operator_response(row)
    if row["insurance_expires_on"] is not None:
        today_result = await session.execute(text("SELECT CURRENT_DATE"))
        if row["insurance_expires_on"] < today_result.scalar_one():
            raise ApiError(
                status_code=422,
                code="OPERATOR_INSURANCE_EXPIRED",
                message="Expired operator insurance evidence cannot be submitted.",
            )
    case_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO operator_verification_cases "
            "(id,operator_user_id,profile_revision,state) "
            "VALUES (:id,:user_id,:revision,'pending')"
        ),
        {
            "id": case_id,
            "user_id": current_user.id,
            "revision": row["verification_revision"],
        },
    )
    await session.execute(
        text(
            "UPDATE operator_profiles SET verification_state='pending',"
            "updated_at=now() WHERE user_id=:user_id"
        ),
        {"user_id": current_user.id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="operator.verification_submitted",
        target_type="operator_verification_case",
        target_id=case_id,
        metadata={"profile_revision": row["verification_revision"]},
    )
    await session.commit()
    return _operator_response(await _load_operator_profile(session, current_user.id))


@admin_router.get(
    "/operators/review-queue",
    response_model=list[OperatorProfileResponse],
    operation_id="listOperatorReviewQueue",
)
async def operator_review_queue(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[OperatorProfileResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT op.user_id,op.business_name,op.legal_name,op.registration_number,"
            "op.license_reference,op.insurance_reference,op.insurance_expires_on,"
            "op.website_url,op.verification_state,op.verification_revision,"
            "op.approved_revision,op.reviewed_at,op.rejection_reason,"
            "op.created_at,op.updated_at FROM operator_profiles op "
            "WHERE op.verification_state='pending' "
            "ORDER BY op.updated_at,op.user_id LIMIT :limit"
        ),
        {"limit": limit},
    )
    return [_operator_response(dict(row)) for row in result.mappings()]


@admin_router.post(
    "/operators/{operator_user_id}/review",
    response_model=OperatorProfileResponse,
    operation_id="reviewOperatorProfile",
)
async def review_operator_profile(
    operator_user_id: UUID,
    payload: OperatorReview,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OperatorProfileResponse:
    _require_reviewer(current_user)
    row = await _load_operator_profile(session, operator_user_id, for_update=True)
    if row["verification_state"] != "pending":
        raise ApiError(
            status_code=409,
            code="OPERATOR_REVIEW_STATE_CONFLICT",
            message="Operator profile is not awaiting review.",
        )
    state = "approved" if payload.approve else "rejected"
    approved_revision = row["verification_revision"] if payload.approve else None
    await session.execute(
        text(
            "UPDATE operator_profiles SET verification_state=:state,"
            "approved_revision=:approved_revision,reviewed_by_user_id=:reviewer,"
            "reviewed_at=now(),rejection_reason=:reason,updated_at=now() "
            "WHERE user_id=:user_id"
        ),
        {
            "state": state,
            "approved_revision": approved_revision,
            "reviewer": current_user.id,
            "reason": None if payload.approve else payload.reason,
            "user_id": operator_user_id,
        },
    )
    await session.execute(
        text(
            "UPDATE operator_verification_cases SET state=:state,"
            "reviewer_user_id=:reviewer,reason=:reason,reviewed_at=now() "
            "WHERE operator_user_id=:user_id AND state='pending'"
        ),
        {
            "state": state,
            "reviewer": current_user.id,
            "reason": payload.reason,
            "user_id": operator_user_id,
        },
    )
    if payload.approve:
        await session.execute(
            text(
                "INSERT INTO user_roles (user_id,role) VALUES (:user_id,'operator') "
                "ON CONFLICT DO NOTHING"
            ),
            {"user_id": operator_user_id},
        )
    else:
        await session.execute(
            text("DELETE FROM user_roles WHERE user_id=:user_id AND role='operator'"),
            {"user_id": operator_user_id},
        )
        await session.execute(
            text(
                "UPDATE travel_programs SET state='paused',updated_at=now() "
                "WHERE operator_user_id=:user_id AND state='published'"
            ),
            {"user_id": operator_user_id},
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=operator_user_id,
        action=f"operator.verification_{state}",
        target_type="operator_profile",
        target_id=operator_user_id,
        metadata={"profile_revision": row["verification_revision"]},
    )
    await enqueue_outbox_event(
        session,
        event_type=f"operator.verification_{state}",
        aggregate_type="operator_profile",
        aggregate_id=operator_user_id,
        recipient_user_id=operator_user_id,
        payload={"operator_user_id": str(operator_user_id), "state": state},
    )
    await session.commit()
    return _operator_response(await _load_operator_profile(session, operator_user_id))


@admin_router.post(
    "/operators/{operator_user_id}/suspend",
    response_model=OperatorProfileResponse,
    operation_id="suspendOperator",
)
async def suspend_operator(
    operator_user_id: UUID,
    payload: OperatorSuspend,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OperatorProfileResponse:
    _require_reviewer(current_user)
    await _load_operator_profile(session, operator_user_id, for_update=True)
    await session.execute(
        text(
            "UPDATE operator_profiles SET verification_state='suspended',"
            "approved_revision=NULL,reviewed_by_user_id=:reviewer,reviewed_at=now(),"
            "rejection_reason=:reason,updated_at=now() WHERE user_id=:user_id"
        ),
        {
            "reviewer": current_user.id,
            "reason": payload.reason,
            "user_id": operator_user_id,
        },
    )
    await session.execute(
        text("DELETE FROM user_roles WHERE user_id=:user_id AND role='operator'"),
        {"user_id": operator_user_id},
    )
    await session.execute(
        text(
            "UPDATE travel_programs SET state='paused',updated_at=now() "
            "WHERE operator_user_id=:user_id AND state='published'"
        ),
        {"user_id": operator_user_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=operator_user_id,
        action="operator.suspended",
        target_type="operator_profile",
        target_id=operator_user_id,
        metadata={"reason_present": True},
    )
    await session.commit()
    return _operator_response(await _load_operator_profile(session, operator_user_id))


@me_router.post(
    "/programs",
    response_model=ProgramResponse,
    status_code=201,
    operation_id="createMyTravelProgram",
)
async def create_program(
    payload: ProgramCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    operator = await _require_current_operator(session, current_user)
    payment_control, refund_responsibility = _responsibility(payload.commerce_mode)
    program_id = uuid4()
    external_url = (
        str(payload.external_booking_url) if payload.external_booking_url is not None else None
    )
    try:
        await session.execute(
            text(
                "INSERT INTO travel_programs "
                "(id,operator_user_id,slug,title,summary,description,category,"
                "commerce_mode,payment_control,refund_responsibility,primary_location,"
                "route_context,duration_minutes,minimum_age,maximum_party_size,"
                "external_booking_url,free_cancellation_hours_before,"
                "refund_percent_after_cutoff) VALUES "
                "(:id,:operator_user_id,:slug,:title,:summary,:description,:category,"
                ":commerce_mode,:payment_control,:refund_responsibility,"
                "ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,"
                ":route_context,:duration_minutes,:minimum_age,:maximum_party_size,"
                ":external_booking_url,:free_cancellation_hours_before,"
                ":refund_percent_after_cutoff)"
            ),
            {
                "id": program_id,
                "operator_user_id": current_user.id,
                "slug": payload.slug,
                "title": payload.title,
                "summary": payload.summary,
                "description": payload.description,
                "category": payload.category.value,
                "commerce_mode": payload.commerce_mode.value,
                "payment_control": payment_control,
                "refund_responsibility": refund_responsibility,
                "latitude": payload.primary_latitude,
                "longitude": payload.primary_longitude,
                "route_context": payload.route_context,
                "duration_minutes": payload.duration_minutes,
                "minimum_age": payload.minimum_age,
                "maximum_party_size": payload.maximum_party_size,
                "external_booking_url": external_url,
                "free_cancellation_hours_before": payload.free_cancellation_hours_before,
                "refund_percent_after_cutoff": payload.refund_percent_after_cutoff,
            },
        )
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="PROGRAM_SLUG_CONFLICT",
            message="That travel-program slug is already in use.",
        ) from None
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
    )
    await _insert_program_revision(
        session,
        program=program,
        created_by_user_id=current_user.id,
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.created",
        target_type="travel_program",
        target_id=program_id,
        metadata={
            "commerce_mode": payload.commerce_mode.value,
            "operator_revision": operator["verification_revision"],
        },
    )
    await session.commit()
    return _program_response(
        await _load_program(session, program_id, operator_user_id=current_user.id)
    )


@me_router.patch(
    "/programs/{program_id}",
    response_model=ProgramResponse,
    operation_id="updateMyTravelProgram",
)
async def update_program(
    program_id: UUID,
    payload: ProgramUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
        for_update=True,
    )
    if program["state"] == "archived":
        raise ApiError(
            status_code=409,
            code="PROGRAM_ARCHIVED",
            message="Archived travel programs cannot be edited.",
        )
    fields = payload.model_fields_set
    lat_set = "primary_latitude" in fields
    lon_set = "primary_longitude" in fields
    if lat_set != lon_set:
        raise ApiError(
            status_code=422,
            code="PROGRAM_LOCATION_INVALID",
            message="Latitude and longitude must be updated together.",
        )
    updates = {
        "title": payload.title if "title" in fields else program["title"],
        "summary": payload.summary if "summary" in fields else program["summary"],
        "description": (payload.description if "description" in fields else program["description"]),
        "category": (
            payload.category.value
            if "category" in fields and payload.category is not None
            else program["category"]
        ),
        "latitude": (payload.primary_latitude if lat_set else program["primary_latitude"]),
        "longitude": (payload.primary_longitude if lon_set else program["primary_longitude"]),
        "route_context": (
            payload.route_context if "route_context" in fields else program["route_context"]
        ),
        "duration_minutes": (
            payload.duration_minutes
            if "duration_minutes" in fields
            else program["duration_minutes"]
        ),
        "minimum_age": (payload.minimum_age if "minimum_age" in fields else program["minimum_age"]),
        "maximum_party_size": (
            payload.maximum_party_size
            if "maximum_party_size" in fields
            else program["maximum_party_size"]
        ),
        "free_cancellation_hours_before": (
            payload.free_cancellation_hours_before
            if "free_cancellation_hours_before" in fields
            else program["free_cancellation_hours_before"]
        ),
        "refund_percent_after_cutoff": (
            payload.refund_percent_after_cutoff
            if "refund_percent_after_cutoff" in fields
            else program["refund_percent_after_cutoff"]
        ),
    }
    external_url = program["external_booking_url"]
    if "external_booking_url" in fields:
        external_url = (
            str(payload.external_booking_url) if payload.external_booking_url is not None else None
        )
    if program["commerce_mode"] == "affiliate" and external_url is None:
        raise ApiError(
            status_code=422,
            code="PROGRAM_AFFILIATE_URL_REQUIRED",
            message="Affiliate programs require an external booking URL.",
        )
    if program["commerce_mode"] != "affiliate" and external_url is not None:
        raise ApiError(
            status_code=422,
            code="PROGRAM_EXTERNAL_URL_FORBIDDEN",
            message="Only affiliate programs may define an external booking URL.",
        )
    await session.execute(
        text(
            "UPDATE travel_programs SET title=:title,summary=:summary,"
            "description=:description,category=:category,"
            "primary_location="
            "ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,"
            "route_context=:route_context,duration_minutes=:duration_minutes,"
            "minimum_age=:minimum_age,maximum_party_size=:maximum_party_size,"
            "external_booking_url=:external_booking_url,"
            "free_cancellation_hours_before=:free_cancellation_hours_before,"
            "refund_percent_after_cutoff=:refund_percent_after_cutoff,"
            "state='draft',verification_revision=verification_revision+1,"
            "approved_revision=NULL,updated_at=now() WHERE id=:program_id"
        ),
        {
            **updates,
            "external_booking_url": external_url,
            "program_id": program_id,
        },
    )
    await session.execute(
        text(
            "UPDATE travel_program_verification_cases SET state='superseded' "
            "WHERE program_id=:program_id AND state='pending'"
        ),
        {"program_id": program_id},
    )
    refreshed = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
    )
    await _insert_program_revision(
        session,
        program=refreshed,
        created_by_user_id=current_user.id,
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.revised",
        target_type="travel_program",
        target_id=program_id,
        metadata={"revision": refreshed["verification_revision"]},
    )
    await session.commit()
    return _program_response(
        await _load_program(session, program_id, operator_user_id=current_user.id)
    )


@me_router.post(
    "/programs/{program_id}/submit",
    response_model=ProgramResponse,
    operation_id="submitMyTravelProgram",
)
async def submit_program(
    program_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
        for_update=True,
    )
    if program["state"] not in {"draft", "rejected", "paused"}:
        raise ApiError(
            status_code=409,
            code="PROGRAM_SUBMISSION_STATE_CONFLICT",
            message="Travel program cannot be submitted in its current state.",
        )
    case_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO travel_program_verification_cases "
            "(id,program_id,program_revision,state) "
            "VALUES (:id,:program_id,:revision,'pending')"
        ),
        {
            "id": case_id,
            "program_id": program_id,
            "revision": program["verification_revision"],
        },
    )
    await session.execute(
        text("UPDATE travel_programs SET state='submitted',updated_at=now() WHERE id=:program_id"),
        {"program_id": program_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.submitted",
        target_type="travel_program",
        target_id=program_id,
        metadata={"revision": program["verification_revision"]},
    )
    await session.commit()
    return _program_response(
        await _load_program(session, program_id, operator_user_id=current_user.id)
    )


@admin_router.get(
    "/programs/review-queue",
    response_model=list[ProgramResponse],
    operation_id="listProgramReviewQueue",
)
async def program_review_queue(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ProgramResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT p.id,p.operator_user_id,op.business_name AS operator_business_name,"
            "p.slug,p.title,p.summary,p.description,p.category,p.commerce_mode,"
            "p.payment_control,p.refund_responsibility,"
            "ST_Y(p.primary_location::geometry)::float8 AS primary_latitude,"
            "ST_X(p.primary_location::geometry)::float8 AS primary_longitude,"
            "p.route_context,p.duration_minutes,p.minimum_age,p.maximum_party_size,"
            "p.state,p.verification_revision,p.approved_revision,p.created_at,p.updated_at "
            "FROM travel_programs p JOIN operator_profiles op "
            "ON op.user_id=p.operator_user_id "
            "WHERE p.state='submitted' ORDER BY p.updated_at,p.id LIMIT :limit"
        ),
        {"limit": limit},
    )
    return [_program_response(dict(row)) for row in result.mappings()]


@admin_router.post(
    "/programs/{program_id}/review",
    response_model=ProgramResponse,
    operation_id="reviewTravelProgram",
)
async def review_program(
    program_id: UUID,
    payload: ProgramReview,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    _require_reviewer(current_user)
    program = await _load_program(session, program_id, for_update=True)
    if program["state"] != "submitted":
        raise ApiError(
            status_code=409,
            code="PROGRAM_REVIEW_STATE_CONFLICT",
            message="Travel program is not awaiting review.",
        )
    operator = await _load_operator_profile(
        session,
        program["operator_user_id"],
    )
    if (
        operator["verification_state"] != "approved"
        or operator["approved_revision"] != operator["verification_revision"]
    ):
        raise ApiError(
            status_code=409,
            code="PROGRAM_OPERATOR_NOT_VERIFIED",
            message="Operator verification must be current before program approval.",
        )
    state = "approved" if payload.approve else "rejected"
    approved_revision = program["verification_revision"] if payload.approve else None
    await session.execute(
        text(
            "UPDATE travel_programs SET state=:state,approved_revision=:revision,"
            "updated_at=now() WHERE id=:program_id"
        ),
        {
            "state": state,
            "revision": approved_revision,
            "program_id": program_id,
        },
    )
    await session.execute(
        text(
            "UPDATE travel_program_verification_cases SET state=:state,"
            "reviewer_user_id=:reviewer,reason=:reason,reviewed_at=now() "
            "WHERE program_id=:program_id AND state='pending'"
        ),
        {
            "state": state,
            "reviewer": current_user.id,
            "reason": payload.reason,
            "program_id": program_id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=program["operator_user_id"],
        action=f"program.review_{state}",
        target_type="travel_program",
        target_id=program_id,
        metadata={"revision": program["verification_revision"]},
    )
    await enqueue_outbox_event(
        session,
        event_type=f"program.review_{state}",
        aggregate_type="travel_program",
        aggregate_id=program_id,
        recipient_user_id=program["operator_user_id"],
        payload={"program_id": str(program_id), "state": state},
    )
    await session.commit()
    return _program_response(await _load_program(session, program_id))


@me_router.post(
    "/programs/{program_id}/publish",
    response_model=ProgramResponse,
    operation_id="publishMyTravelProgram",
)
async def publish_program(
    program_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
        for_update=True,
    )
    if (
        program["state"] != "approved"
        or program["approved_revision"] != program["verification_revision"]
    ):
        raise ApiError(
            status_code=409,
            code="PROGRAM_APPROVAL_REQUIRED",
            message="Current program revision must be approved before publication.",
        )
    departure_result = await session.execute(
        text(
            "SELECT 1 FROM travel_program_departures WHERE program_id=:program_id "
            "AND status='scheduled' AND starts_at>now() LIMIT 1"
        ),
        {"program_id": program_id},
    )
    if departure_result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=409,
            code="PROGRAM_DEPARTURE_REQUIRED",
            message="At least one future scheduled departure is required.",
        )
    await session.execute(
        text("UPDATE travel_programs SET state='published',updated_at=now() WHERE id=:program_id"),
        {"program_id": program_id},
    )
    await session.commit()
    return _program_response(
        await _load_program(session, program_id, operator_user_id=current_user.id)
    )


@me_router.post(
    "/programs/{program_id}/pause",
    response_model=ProgramResponse,
    operation_id="pauseMyTravelProgram",
)
async def pause_program(
    program_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProgramResponse:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
        for_update=True,
    )
    if program["state"] != "published":
        raise ApiError(
            status_code=409,
            code="PROGRAM_NOT_PUBLISHED",
            message="Only a published travel program can be paused.",
        )
    await session.execute(
        text("UPDATE travel_programs SET state='paused',updated_at=now() WHERE id=:program_id"),
        {"program_id": program_id},
    )
    await session.commit()
    return _program_response(
        await _load_program(session, program_id, operator_user_id=current_user.id)
    )


@me_router.post(
    "/programs/{program_id}/departures",
    response_model=DepartureResponse,
    status_code=201,
    operation_id="createProgramDeparture",
)
async def create_departure(
    program_id: UUID,
    payload: DepartureCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> DepartureResponse:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
    )
    if program["state"] not in {"approved", "published", "paused"}:
        raise ApiError(
            status_code=409,
            code="PROGRAM_APPROVAL_REQUIRED",
            message="Program approval is required before scheduling departures.",
        )
    now = datetime.now(UTC)
    if payload.starts_at <= now:
        raise ApiError(
            status_code=422,
            code="PROGRAM_DEPARTURE_IN_PAST",
            message="Program departure must start in the future.",
        )
    if program["commerce_mode"] == "marketplace_booking":
        if payload.unit_price_minor is None or payload.currency is None:
            raise ApiError(
                status_code=422,
                code="PROGRAM_PRICE_REQUIRED",
                message="Marketplace-booked departures require an internal price.",
            )
    elif payload.unit_price_minor is not None or payload.currency is not None:
        raise ApiError(
            status_code=422,
            code="PROGRAM_EXTERNAL_COMMERCE_PRICE",
            message="Lead and affiliate departures cannot set NomadGrid booking prices.",
        )
    departure_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO travel_program_departures "
                "(id,program_id,starts_at,ends_at,capacity,unit_price_minor,currency) "
                "VALUES (:id,:program_id,:starts_at,:ends_at,:capacity,"
                ":unit_price_minor,:currency)"
            ),
            {
                "id": departure_id,
                "program_id": program_id,
                "starts_at": payload.starts_at,
                "ends_at": payload.ends_at,
                "capacity": payload.capacity,
                "unit_price_minor": payload.unit_price_minor,
                "currency": payload.currency,
            },
        )
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="PROGRAM_DEPARTURE_CONFLICT",
            message="A departure already exists for that program and start time.",
        ) from None
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.departure_created",
        target_type="travel_program_departure",
        target_id=departure_id,
        metadata={"program_id": str(program_id)},
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,program_id,starts_at,ends_at,capacity,unit_price_minor,"
            "currency,status FROM travel_program_departures WHERE id=:id"
        ),
        {"id": departure_id},
    )
    return _departure_response(dict(result.mappings().one()), 0)


@public_router.get(
    "",
    response_model=list[ProgramResponse],
    operation_id="listPublicTravelPrograms",
)
async def list_public_programs(
    session: SessionDep,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(default=None, gt=0, le=_MAX_PUBLIC_RADIUS_KM),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ProgramResponse]:
    geo_filter = ""
    params: dict[str, object] = {"limit": limit}
    if any(value is not None for value in (lat, lon, radius_km)):
        if lat is None or lon is None or radius_km is None:
            raise ApiError(
                status_code=422,
                code="PROGRAM_GEO_FILTER_INVALID",
                message="lat, lon and radius_km must be supplied together.",
            )
        geo_filter = (
            " AND ST_DWithin(p.primary_location,"
            "ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography,:radius_m)"
        )
        params.update({"lat": lat, "lon": lon, "radius_m": radius_km * 1000})
    result = await session.execute(
        text(
            "SELECT p.id,p.operator_user_id,op.business_name AS operator_business_name,"
            "p.slug,p.title,p.summary,p.description,p.category,p.commerce_mode,"
            "p.payment_control,p.refund_responsibility,"
            "ST_Y(p.primary_location::geometry)::float8 AS primary_latitude,"
            "ST_X(p.primary_location::geometry)::float8 AS primary_longitude,"
            "p.route_context,p.duration_minutes,p.minimum_age,p.maximum_party_size,"
            "p.state,p.verification_revision,p.approved_revision,p.created_at,p.updated_at "
            "FROM travel_programs p JOIN operator_profiles op "
            "ON op.user_id=p.operator_user_id "
            "WHERE p.state='published' AND op.verification_state='approved' "
            "AND op.approved_revision=op.verification_revision"
            + geo_filter
            + " ORDER BY p.created_at DESC,p.id DESC LIMIT :limit"
        ),
        params,
    )
    return [_program_response(dict(row)) for row in result.mappings()]


@public_router.get(
    "/{program_id}",
    response_model=ProgramResponse,
    operation_id="getPublicTravelProgram",
)
async def get_public_program(
    program_id: UUID,
    session: SessionDep,
) -> ProgramResponse:
    return _program_response(await _load_program(session, program_id, public_only=True))


@public_router.get(
    "/{program_id}/departures",
    response_model=list[DepartureResponse],
    operation_id="listPublicProgramDepartures",
)
async def list_public_departures(
    program_id: UUID,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[DepartureResponse]:
    await _load_program(session, program_id, public_only=True)
    result = await session.execute(
        text(
            "SELECT id,program_id,starts_at,ends_at,capacity,unit_price_minor,"
            "currency,status FROM travel_program_departures "
            "WHERE program_id=:program_id AND status='scheduled' "
            "AND starts_at>now() ORDER BY starts_at,id LIMIT :limit"
        ),
        {"program_id": program_id, "limit": limit},
    )
    responses: list[DepartureResponse] = []
    for row in result.mappings():
        reserved = await _reserved_participants(session, row["id"])
        responses.append(_departure_response(dict(row), reserved))
    return responses


async def _validate_departure_for_program(
    session: SessionDep,
    *,
    program_id: UUID,
    departure_id: UUID | None,
) -> None:
    if departure_id is None:
        return
    result = await session.execute(
        text(
            "SELECT 1 FROM travel_program_departures WHERE id=:departure_id "
            "AND program_id=:program_id AND status='scheduled' AND starts_at>now()"
        ),
        {"departure_id": departure_id, "program_id": program_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=422,
            code="PROGRAM_DEPARTURE_INVALID",
            message="Departure is not an active future departure for this program.",
        )


@me_router.post(
    "/programs/{program_id}/lead",
    response_model=LeadResponse,
    status_code=201,
    operation_id="createProgramLead",
)
async def create_program_lead(
    program_id: UUID,
    payload: LeadCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(
        alias="X-Idempotency-Key",
        min_length=8,
        max_length=120,
    ),
) -> LeadResponse:
    program = await _load_program(session, program_id, public_only=True)
    if program["commerce_mode"] != "lead":
        raise ApiError(
            status_code=409,
            code="PROGRAM_NOT_LEAD_MODE",
            message="This travel program does not use lead-only commerce.",
        )
    existing_result = await session.execute(
        text(
            "SELECT id,program_id,traveller_user_id,departure_id,state,message,"
            "created_at,updated_at FROM travel_program_leads "
            "WHERE traveller_user_id=:user_id AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if (
            existing["program_id"] != program_id
            or existing["departure_id"] != payload.departure_id
            or existing["message"] != payload.message
        ):
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was used with different lead input.",
            )
        return LeadResponse.model_validate(dict(existing))
    await _validate_departure_for_program(
        session,
        program_id=program_id,
        departure_id=payload.departure_id,
    )
    lead_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO travel_program_leads "
            "(id,program_id,traveller_user_id,departure_id,idempotency_key,message) "
            "VALUES (:id,:program_id,:traveller_user_id,:departure_id,:key,:message)"
        ),
        {
            "id": lead_id,
            "program_id": program_id,
            "traveller_user_id": current_user.id,
            "departure_id": payload.departure_id,
            "key": idempotency_key,
            "message": payload.message,
        },
    )
    await enqueue_outbox_event(
        session,
        event_type="program.lead_created",
        aggregate_type="travel_program_lead",
        aggregate_id=lead_id,
        recipient_user_id=program["operator_user_id"],
        payload={
            "lead_id": str(lead_id),
            "program_id": str(program_id),
            "traveller_user_id": str(current_user.id),
            "departure_id": (
                str(payload.departure_id) if payload.departure_id is not None else None
            ),
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.lead_created",
        target_type="travel_program_lead",
        target_id=lead_id,
        metadata={"program_id": str(program_id)},
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,program_id,traveller_user_id,departure_id,state,message,"
            "created_at,updated_at FROM travel_program_leads WHERE id=:id"
        ),
        {"id": lead_id},
    )
    return LeadResponse.model_validate(dict(result.mappings().one()))


@me_router.get(
    "/partner/leads",
    response_model=list[LeadResponse],
    operation_id="listMyPartnerLeads",
)
async def list_partner_leads(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[LeadResponse]:
    await _require_current_operator(session, current_user)
    result = await session.execute(
        text(
            "SELECT l.id,l.program_id,l.traveller_user_id,l.departure_id,"
            "l.state,l.message,l.created_at,l.updated_at "
            "FROM travel_program_leads l JOIN travel_programs p ON p.id=l.program_id "
            "WHERE p.operator_user_id=:operator_user_id "
            "ORDER BY l.created_at DESC,l.id DESC LIMIT :limit"
        ),
        {"operator_user_id": current_user.id, "limit": limit},
    )
    return [LeadResponse.model_validate(dict(row)) for row in result.mappings()]


@me_router.patch(
    "/partner/leads/{lead_id}",
    response_model=LeadResponse,
    operation_id="updateMyPartnerLead",
)
async def update_partner_lead(
    lead_id: UUID,
    payload: LeadStateUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> LeadResponse:
    await _require_current_operator(session, current_user)
    result = await session.execute(
        text(
            "UPDATE travel_program_leads l SET state=:state,updated_at=now() "
            "FROM travel_programs p WHERE l.id=:lead_id AND p.id=l.program_id "
            "AND p.operator_user_id=:operator_user_id "
            "RETURNING l.id,l.program_id,l.traveller_user_id,l.departure_id,"
            "l.state,l.message,l.created_at,l.updated_at"
        ),
        {
            "state": payload.state,
            "lead_id": lead_id,
            "operator_user_id": current_user.id,
        },
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_LEAD_NOT_FOUND",
            message="Program lead not found.",
        )
    await session.commit()
    return LeadResponse.model_validate(dict(row))


def _attributed_url(url: str, token: str) -> str:
    split = urlsplit(url)
    query = parse_qsl(split.query, keep_blank_values=True)
    query.append(("nomadgrid_ref", token))
    return urlunsplit(
        (
            split.scheme,
            split.netloc,
            split.path,
            urlencode(query),
            split.fragment,
        )
    )


@me_router.post(
    "/programs/{program_id}/affiliate-referral",
    response_model=ReferralResponse,
    status_code=201,
    operation_id="createProgramAffiliateReferral",
)
async def create_affiliate_referral(
    program_id: UUID,
    payload: ReferralCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(
        alias="X-Idempotency-Key",
        min_length=8,
        max_length=120,
    ),
) -> ReferralResponse:
    program = await _load_program(session, program_id, public_only=True)
    if program["commerce_mode"] != "affiliate":
        raise ApiError(
            status_code=409,
            code="PROGRAM_NOT_AFFILIATE_MODE",
            message="This travel program does not use affiliate commerce.",
        )
    existing_result = await session.execute(
        text(
            "SELECT id,program_id,departure_id,attribution_token,"
            "target_url_snapshot,created_at FROM travel_program_referrals "
            "WHERE traveller_user_id=:user_id AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if existing["program_id"] != program_id or existing["departure_id"] != payload.departure_id:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was used with different referral input.",
            )
        return ReferralResponse(
            id=existing["id"],
            program_id=existing["program_id"],
            departure_id=existing["departure_id"],
            attribution_token=existing["attribution_token"],
            target_url=existing["target_url_snapshot"],
            created_at=existing["created_at"],
        )
    await _validate_departure_for_program(
        session,
        program_id=program_id,
        departure_id=payload.departure_id,
    )
    base_url = program["external_booking_url"]
    if not isinstance(base_url, str):
        raise ApiError(
            status_code=409,
            code="PROGRAM_AFFILIATE_URL_MISSING",
            message="Affiliate handoff URL is unavailable.",
        )
    referral_id = uuid4()
    token = uuid4().hex
    target_url = _attributed_url(base_url, token)
    await session.execute(
        text(
            "INSERT INTO travel_program_referrals "
            "(id,program_id,traveller_user_id,departure_id,attribution_token,"
            "idempotency_key,target_url_snapshot) VALUES "
            "(:id,:program_id,:traveller_user_id,:departure_id,:token,:key,:url)"
        ),
        {
            "id": referral_id,
            "program_id": program_id,
            "traveller_user_id": current_user.id,
            "departure_id": payload.departure_id,
            "token": token,
            "key": idempotency_key,
            "url": target_url,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.affiliate_referral_created",
        target_type="travel_program_referral",
        target_id=referral_id,
        metadata={"program_id": str(program_id)},
    )
    await session.commit()
    return ReferralResponse(
        id=referral_id,
        program_id=program_id,
        departure_id=payload.departure_id,
        attribution_token=token,
        target_url=target_url,
        created_at=datetime.now(UTC),
    )


@me_router.post(
    "/program-departures/{departure_id}/bookings",
    response_model=ProgramBookingResponse,
    status_code=201,
    operation_id="createProgramMarketplaceBooking",
)
async def create_program_booking(
    departure_id: UUID,
    payload: ProgramBookingCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(
        alias="X-Idempotency-Key",
        min_length=8,
        max_length=120,
    ),
) -> ProgramBookingResponse:
    existing_result = await session.execute(
        text(
            "SELECT id,program_id,departure_id,traveller_user_id,participant_count,"
            "status,currency,unit_price_minor,total_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "payment_expires_at,confirmed_at,cancelled_at,created_at "
            "FROM travel_program_bookings WHERE traveller_user_id=:user_id "
            "AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if (
            existing["departure_id"] != departure_id
            or existing["participant_count"] != payload.participant_count
        ):
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was used with different booking input.",
            )
        return _booking_response(dict(existing))
    result = await session.execute(
        text(
            "SELECT d.id,d.program_id,d.starts_at,d.ends_at,d.capacity,"
            "d.unit_price_minor,d.currency,d.status,p.maximum_party_size,"
            "p.state AS program_state,p.commerce_mode,"
            "p.free_cancellation_hours_before,p.refund_percent_after_cutoff,"
            "p.operator_user_id,op.verification_state,"
            "op.verification_revision,op.approved_revision "
            "FROM travel_program_departures d "
            "JOIN travel_programs p ON p.id=d.program_id "
            "JOIN operator_profiles op ON op.user_id=p.operator_user_id "
            "WHERE d.id=:departure_id FOR UPDATE OF d"
        ),
        {"departure_id": departure_id},
    )
    departure = result.mappings().one_or_none()
    if departure is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_DEPARTURE_NOT_FOUND",
            message="Program departure not found.",
        )
    if (
        departure["program_state"] != "published"
        or departure["commerce_mode"] != "marketplace_booking"
        or departure["status"] != "scheduled"
        or departure["starts_at"] <= datetime.now(UTC)
        or departure["verification_state"] != "approved"
        or departure["approved_revision"] != departure["verification_revision"]
    ):
        raise ApiError(
            status_code=409,
            code="PROGRAM_DEPARTURE_NOT_BOOKABLE",
            message="Program departure is not available for marketplace booking.",
        )
    if payload.participant_count > departure["maximum_party_size"]:
        raise ApiError(
            status_code=422,
            code="PROGRAM_PARTY_TOO_LARGE",
            message="Participant count exceeds the program party-size limit.",
        )
    reserved = await _reserved_participants(session, departure_id)
    if reserved + payload.participant_count > departure["capacity"]:
        raise ApiError(
            status_code=409,
            code="PROGRAM_CAPACITY_UNAVAILABLE",
            message="Program departure does not have enough remaining capacity.",
        )
    unit_price_minor = departure["unit_price_minor"]
    currency = departure["currency"]
    if unit_price_minor is None or currency is None:
        raise ApiError(
            status_code=409,
            code="PROGRAM_PRICE_UNAVAILABLE",
            message="Marketplace program price is unavailable.",
        )
    total_minor = int(unit_price_minor) * payload.participant_count
    booking_id = uuid4()
    payment_expires_at = datetime.now(UTC) + timedelta(minutes=_PAYMENT_WINDOW_MINUTES)
    await session.execute(
        text(
            "INSERT INTO travel_program_bookings "
            "(id,program_id,departure_id,traveller_user_id,participant_count,"
            "idempotency_key,currency,unit_price_minor,total_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "payment_expires_at) VALUES "
            "(:id,:program_id,:departure_id,:traveller_user_id,:participant_count,"
            ":key,:currency,:unit_price_minor,:total_minor,"
            ":free_cancellation_hours_before,:refund_percent_after_cutoff,"
            ":payment_expires_at)"
        ),
        {
            "id": booking_id,
            "program_id": departure["program_id"],
            "departure_id": departure_id,
            "traveller_user_id": current_user.id,
            "participant_count": payload.participant_count,
            "key": idempotency_key,
            "currency": currency,
            "unit_price_minor": unit_price_minor,
            "total_minor": total_minor,
            "free_cancellation_hours_before": (departure["free_cancellation_hours_before"]),
            "refund_percent_after_cutoff": departure["refund_percent_after_cutoff"],
            "payment_expires_at": payment_expires_at,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.booking_created",
        target_type="travel_program_booking",
        target_id=booking_id,
        metadata={
            "program_id": str(departure["program_id"]),
            "participant_count": payload.participant_count,
            "currency": currency,
        },
    )
    await session.commit()
    return _booking_response(await _load_booking(session, booking_id, current_user.id))


@me_router.get(
    "/program-bookings",
    response_model=list[ProgramBookingResponse],
    operation_id="listMyProgramBookings",
)
async def list_program_bookings(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[ProgramBookingResponse]:
    await session.execute(
        text(
            "UPDATE travel_program_bookings SET status='expired',updated_at=now() "
            "WHERE traveller_user_id=:user_id AND status='pending_payment' "
            "AND payment_expires_at<=now()"
        ),
        {"user_id": current_user.id},
    )
    result = await session.execute(
        text(
            "SELECT id,program_id,departure_id,traveller_user_id,participant_count,"
            "status,currency,unit_price_minor,total_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "payment_expires_at,confirmed_at,cancelled_at,created_at "
            "FROM travel_program_bookings WHERE traveller_user_id=:user_id "
            "ORDER BY created_at DESC,id DESC LIMIT :limit"
        ),
        {"user_id": current_user.id, "limit": limit},
    )
    await session.commit()
    return [_booking_response(dict(row)) for row in result.mappings()]


@me_router.post(
    "/program-bookings/{booking_id}/payment-order",
    response_model=ProgramPaymentOrderResponse,
    status_code=201,
    operation_id="createProgramPaymentOrder",
)
async def create_program_payment_order(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(
        alias="X-Idempotency-Key",
        min_length=8,
        max_length=120,
    ),
) -> ProgramPaymentOrderResponse:
    existing_result = await session.execute(
        text(
            "SELECT id,program_booking_id,traveller_user_id,provider,"
            "provider_order_id,amount_minor,currency,status,idempotency_key "
            "FROM travel_program_payment_orders WHERE traveller_user_id=:user_id "
            "AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if existing["program_booking_id"] != booking_id:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was used for another program payment.",
            )
        return _payment_order_response(dict(existing), provider)
    booking = await _load_booking(
        session,
        booking_id,
        current_user.id,
        for_update=True,
    )
    if booking["status"] == "pending_payment" and booking["payment_expires_at"] <= datetime.now(
        UTC
    ):
        await session.execute(
            text(
                "UPDATE travel_program_bookings SET status='expired',updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id},
        )
        await session.commit()
        raise ApiError(
            status_code=409,
            code="PROGRAM_BOOKING_PAYMENT_EXPIRED",
            message="Program booking payment window has expired.",
        )
    if booking["status"] != "pending_payment":
        raise ApiError(
            status_code=409,
            code="PROGRAM_BOOKING_NOT_PAYABLE",
            message="Program booking is not payable in its current state.",
        )
    booking_order = await session.execute(
        text("SELECT id FROM travel_program_payment_orders WHERE program_booking_id=:booking_id"),
        {"booking_id": booking_id},
    )
    if booking_order.scalar_one_or_none() is not None:
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_ORDER_EXISTS",
            message="Program booking already has a payment order.",
        )
    order_id = uuid4()
    try:
        provider_order = await provider.create_order(
            amount_minor=booking["total_minor"],
            currency=booking["currency"],
            receipt=f"ngp-{order_id.hex}",
            notes={
                "program_booking_id": str(booking_id),
                "program_id": str(booking["program_id"]),
            },
        )
    except PaymentProviderError as exc:
        await session.rollback()
        raise provider_error(exc) from exc
    if (
        provider_order.amount_minor != booking["total_minor"]
        or provider_order.currency != booking["currency"]
    ):
        await session.rollback()
        raise ApiError(
            status_code=502,
            code="PROGRAM_PAYMENT_PROVIDER_ORDER_MISMATCH",
            message="Payment provider returned unexpected program-order money fields.",
        )
    await session.execute(
        text(
            "INSERT INTO travel_program_payment_orders "
            "(id,program_booking_id,traveller_user_id,provider,provider_order_id,"
            "amount_minor,currency,status,idempotency_key) VALUES "
            "(:id,:booking_id,:traveller_user_id,:provider,:provider_order_id,"
            ":amount_minor,:currency,'created',:key)"
        ),
        {
            "id": order_id,
            "booking_id": booking_id,
            "traveller_user_id": current_user.id,
            "provider": provider.name,
            "provider_order_id": provider_order.id,
            "amount_minor": booking["total_minor"],
            "currency": booking["currency"],
            "key": idempotency_key,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.payment_order_created",
        target_type="travel_program_payment_order",
        target_id=order_id,
        metadata={"currency": booking["currency"]},
    )
    await session.commit()
    row = await _load_program_payment_order(session, order_id, current_user.id)
    return _payment_order_response(row, provider)


@me_router.post(
    "/program-payment-orders/{payment_order_id}/verify-checkout",
    response_model=ProgramPaymentOrderResponse,
    operation_id="verifyProgramPaymentCheckout",
)
async def verify_program_payment_checkout(
    payment_order_id: UUID,
    payload: CheckoutVerification,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> ProgramPaymentOrderResponse:
    order = await _load_program_payment_order(
        session,
        payment_order_id,
        current_user.id,
    )
    if order["provider"] != provider.name:
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_PROVIDER_MISMATCH",
            message="Program payment order belongs to a different provider.",
        )
    if not provider.verify_checkout_signature(
        order_id=order["provider_order_id"],
        payment_id=payload.provider_payment_id,
        signature=payload.provider_signature,
    ):
        raise ApiError(
            status_code=400,
            code="PROGRAM_PAYMENT_SIGNATURE_INVALID",
            message="Program payment checkout signature is invalid.",
        )
    try:
        payment = await provider.fetch_payment(payload.provider_payment_id)
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    if payment.status != "captured":
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_NOT_CAPTURED",
            message="Program payment is authentic but not captured.",
        )
    if (
        payment.order_id != order["provider_order_id"]
        or payment.amount_minor != order["amount_minor"]
        or payment.currency != order["currency"]
    ):
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_CAPTURE_MISMATCH",
            message="Captured program payment does not match the payment order.",
        )
    booking = await _load_booking(
        session,
        order["program_booking_id"],
        current_user.id,
        for_update=True,
    )
    existing_payment = await session.execute(
        text(
            "SELECT program_payment_order_id FROM travel_program_payment_transactions "
            "WHERE provider_payment_id=:provider_payment_id"
        ),
        {"provider_payment_id": payment.id},
    )
    transaction_order_id = existing_payment.scalar_one_or_none()
    if transaction_order_id is not None and transaction_order_id != payment_order_id:
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_ALREADY_APPLIED",
            message="Captured payment is already linked to another program order.",
        )
    if transaction_order_id is None:
        await session.execute(
            text(
                "INSERT INTO travel_program_payment_transactions "
                "(id,program_payment_order_id,provider_payment_id,amount_minor,"
                "currency,status) VALUES "
                "(:id,:order_id,:provider_payment_id,:amount_minor,:currency,'captured')"
            ),
            {
                "id": uuid4(),
                "order_id": payment_order_id,
                "provider_payment_id": payment.id,
                "amount_minor": payment.amount_minor,
                "currency": payment.currency,
            },
        )
    await session.execute(
        text(
            "UPDATE travel_program_payment_orders SET status='paid',updated_at=now() WHERE id=:id"
        ),
        {"id": payment_order_id},
    )
    if booking["status"] == "confirmed":
        await session.commit()
        refreshed = await _load_program_payment_order(
            session,
            payment_order_id,
            current_user.id,
        )
        return _payment_order_response(refreshed, provider)
    if booking["status"] != "pending_payment" or booking["payment_expires_at"] <= datetime.now(UTC):
        refund_key = f"program-expired-capture:{booking['id']}"
        try:
            provider_refund = await provider.create_refund(
                payment_id=payment.id,
                amount_minor=payment.amount_minor,
                idempotency_key=refund_key,
                notes={"program_booking_id": str(booking["id"])},
            )
        except PaymentProviderError as exc:
            await session.execute(
                text(
                    "UPDATE travel_program_bookings "
                    "SET status='cancellation_pending',updated_at=now() WHERE id=:id"
                ),
                {"id": booking["id"]},
            )
            await session.commit()
            raise provider_error(exc) from exc
        refund_status = (
            provider_refund.status
            if provider_refund.status in {"pending", "processed", "failed"}
            else "pending"
        )
        transaction_result = await session.execute(
            text(
                "SELECT id FROM travel_program_payment_transactions "
                "WHERE program_payment_order_id=:order_id "
                "AND provider_payment_id=:payment_id"
            ),
            {"order_id": payment_order_id, "payment_id": payment.id},
        )
        transaction_id = transaction_result.scalar_one()
        await session.execute(
            text(
                "INSERT INTO travel_program_refunds "
                "(id,program_booking_id,payment_transaction_id,traveller_user_id,"
                "provider_refund_id,amount_minor,currency,status,idempotency_key,reason) "
                "VALUES (:id,:booking_id,:transaction_id,:traveller_user_id,"
                ":provider_refund_id,:amount_minor,:currency,:status,:key,:reason)"
            ),
            {
                "id": uuid4(),
                "booking_id": booking["id"],
                "transaction_id": transaction_id,
                "traveller_user_id": current_user.id,
                "provider_refund_id": provider_refund.id,
                "amount_minor": payment.amount_minor,
                "currency": payment.currency,
                "status": refund_status,
                "key": refund_key,
                "reason": "captured_after_program_booking_expiry",
            },
        )
        final_status = "cancelled" if refund_status == "processed" else "cancellation_pending"
        await session.execute(
            text(
                "UPDATE travel_program_bookings SET status=CAST(:status AS varchar),"
                "cancelled_at=CASE WHEN CAST(:status AS varchar)='cancelled' "
                "THEN now() ELSE cancelled_at END,updated_at=now() WHERE id=:id"
            ),
            {
                "status": final_status,
                "id": booking["id"],
            },
        )
        await session.commit()
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_CAPTURED_AFTER_EXPIRY",
            message="Payment was captured after expiry and entered refund handling.",
        )
    await session.execute(
        text(
            "UPDATE travel_program_bookings SET status='confirmed',"
            "confirmed_at=now(),updated_at=now() WHERE id=:id"
        ),
        {"id": booking["id"]},
    )
    program = await _load_program(session, booking["program_id"])
    for recipient in (current_user.id, program["operator_user_id"]):
        await enqueue_outbox_event(
            session,
            event_type="program.booking_confirmed",
            aggregate_type="travel_program_booking",
            aggregate_id=booking["id"],
            recipient_user_id=recipient,
            payload={
                "program_booking_id": str(booking["id"]),
                "program_id": str(booking["program_id"]),
            },
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.booking_confirmed",
        target_type="travel_program_booking",
        target_id=booking["id"],
        metadata={"currency": booking["currency"]},
    )
    await session.commit()
    refreshed = await _load_program_payment_order(
        session,
        payment_order_id,
        current_user.id,
    )
    return _payment_order_response(refreshed, provider)


@me_router.post(
    "/program-bookings/{booking_id}/cancel",
    response_model=ProgramCancellationResponse,
    operation_id="cancelMyProgramBooking",
)
async def cancel_program_booking(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(
        alias="X-Idempotency-Key",
        min_length=10,
        max_length=120,
    ),
) -> ProgramCancellationResponse:
    booking = await _load_booking(
        session,
        booking_id,
        current_user.id,
        for_update=True,
    )
    existing_refund = await session.execute(
        text(
            "SELECT amount_minor,currency,status,provider_refund_id "
            "FROM travel_program_refunds WHERE traveller_user_id=:user_id "
            "AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    refund_row = existing_refund.mappings().one_or_none()
    if refund_row is not None:
        refreshed = await _load_booking(session, booking_id, current_user.id)
        return ProgramCancellationResponse(
            booking_id=booking_id,
            status=ProgramBookingStatus(str(refreshed["status"])),
            refund_amount_minor=refund_row["amount_minor"],
            currency=refund_row["currency"],
            provider_refund_id=refund_row["provider_refund_id"],
        )
    if booking["status"] in {"cancelled", "expired"}:
        return ProgramCancellationResponse(
            booking_id=booking_id,
            status=ProgramBookingStatus(str(booking["status"])),
            refund_amount_minor=0,
            currency=booking["currency"],
            provider_refund_id=None,
        )
    if booking["status"] == "pending_payment":
        await session.execute(
            text(
                "UPDATE travel_program_bookings SET status='cancelled',"
                "cancelled_at=now(),updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id},
        )
        await session.commit()
        return ProgramCancellationResponse(
            booking_id=booking_id,
            status=ProgramBookingStatus.CANCELLED,
            refund_amount_minor=0,
            currency=booking["currency"],
            provider_refund_id=None,
        )
    if booking["status"] != "confirmed":
        raise ApiError(
            status_code=409,
            code="PROGRAM_BOOKING_CANCELLATION_PENDING",
            message="Program booking cancellation is already being processed.",
        )
    departure_result = await session.execute(
        text("SELECT starts_at FROM travel_program_departures WHERE id=:departure_id"),
        {"departure_id": booking["departure_id"]},
    )
    starts_at = departure_result.scalar_one()
    now = datetime.now(UTC)
    cutoff = starts_at - timedelta(hours=booking["free_cancellation_hours_before"])
    if now < cutoff:
        refund_percent = 100
    elif now < starts_at:
        refund_percent = booking["refund_percent_after_cutoff"]
    else:
        refund_percent = 0
    refund_amount = booking["total_minor"] * refund_percent // 100
    if refund_amount == 0:
        await session.execute(
            text(
                "UPDATE travel_program_bookings SET status='cancelled',"
                "cancelled_at=now(),updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id},
        )
        await session.commit()
        return ProgramCancellationResponse(
            booking_id=booking_id,
            status=ProgramBookingStatus.CANCELLED,
            refund_amount_minor=0,
            currency=booking["currency"],
            provider_refund_id=None,
        )
    payment_result = await session.execute(
        text(
            "SELECT t.id,t.provider_payment_id,o.provider FROM "
            "travel_program_payment_transactions t "
            "JOIN travel_program_payment_orders o "
            "ON o.id=t.program_payment_order_id "
            "WHERE o.program_booking_id=:booking_id AND t.status='captured' "
            "ORDER BY t.created_at DESC LIMIT 1"
        ),
        {"booking_id": booking_id},
    )
    payment = payment_result.mappings().one_or_none()
    if payment is None:
        raise ApiError(
            status_code=409,
            code="PROGRAM_CAPTURED_PAYMENT_NOT_FOUND",
            message="Captured payment is unavailable for program refund.",
        )
    if payment["provider"] != provider.name:
        raise ApiError(
            status_code=409,
            code="PROGRAM_PAYMENT_PROVIDER_MISMATCH",
            message="Program payment belongs to a different provider.",
        )
    try:
        provider_refund = await provider.create_refund(
            payment_id=payment["provider_payment_id"],
            amount_minor=refund_amount,
            idempotency_key=idempotency_key,
            notes={"program_booking_id": str(booking_id)},
        )
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    refund_status = (
        provider_refund.status
        if provider_refund.status in {"pending", "processed", "failed"}
        else "pending"
    )
    await session.execute(
        text(
            "INSERT INTO travel_program_refunds "
            "(id,program_booking_id,payment_transaction_id,traveller_user_id,"
            "provider_refund_id,amount_minor,currency,status,idempotency_key,reason) "
            "VALUES (:id,:booking_id,:transaction_id,:traveller_user_id,"
            ":provider_refund_id,:amount_minor,:currency,:status,:key,:reason)"
        ),
        {
            "id": uuid4(),
            "booking_id": booking_id,
            "transaction_id": payment["id"],
            "traveller_user_id": current_user.id,
            "provider_refund_id": provider_refund.id,
            "amount_minor": refund_amount,
            "currency": booking["currency"],
            "status": refund_status,
            "key": idempotency_key,
            "reason": "traveller_program_cancellation",
        },
    )
    if refund_status == "failed":
        await session.commit()
        raise ApiError(
            status_code=409,
            code="PROGRAM_REFUND_FAILED",
            message="Program refund failed and requires support review.",
        )
    final_status = "cancelled" if refund_status == "processed" else "cancellation_pending"
    await session.execute(
        text(
            "UPDATE travel_program_bookings SET status=:status,"
            "cancelled_at=CASE WHEN :status='cancelled' THEN now() "
            "ELSE cancelled_at END,updated_at=now() WHERE id=:id"
        ),
        {"status": final_status, "id": booking_id},
    )
    if final_status == "cancelled":
        program = await _load_program(session, booking["program_id"])
        for recipient in (current_user.id, program["operator_user_id"]):
            await enqueue_outbox_event(
                session,
                event_type="program.booking_cancelled",
                aggregate_type="travel_program_booking",
                aggregate_id=booking_id,
                recipient_user_id=recipient,
                payload={
                    "program_booking_id": str(booking_id),
                    "program_id": str(booking["program_id"]),
                },
            )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.booking_cancellation_requested",
        target_type="travel_program_booking",
        target_id=booking_id,
        metadata={
            "refund_percent": refund_percent,
            "currency": booking["currency"],
        },
    )
    await session.commit()
    return ProgramCancellationResponse(
        booking_id=booking_id,
        status=ProgramBookingStatus(final_status),
        refund_amount_minor=refund_amount,
        currency=booking["currency"],
        provider_refund_id=provider_refund.id,
    )


@me_router.post(
    "/programs/{program_id}/incidents",
    response_model=IncidentResponse,
    status_code=201,
    operation_id="createProgramIncident",
)
async def create_program_incident(
    program_id: UUID,
    payload: IncidentCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> IncidentResponse:
    if payload.booking_id is not None:
        booking = await _load_booking(
            session,
            payload.booking_id,
            current_user.id,
        )
        if booking["program_id"] != program_id:
            raise ApiError(
                status_code=422,
                code="PROGRAM_INCIDENT_BOOKING_MISMATCH",
                message="Program incident booking belongs to another program.",
            )
    else:
        await _load_program(session, program_id, public_only=True)
    incident_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO travel_program_incidents "
            "(id,program_id,booking_id,reporter_user_id,category,severity,description) "
            "VALUES (:id,:program_id,:booking_id,:reporter_user_id,"
            ":category,:severity,:description)"
        ),
        {
            "id": incident_id,
            "program_id": program_id,
            "booking_id": payload.booking_id,
            "reporter_user_id": current_user.id,
            "category": payload.category,
            "severity": payload.severity,
            "description": payload.description,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.incident_reported",
        target_type="travel_program_incident",
        target_id=incident_id,
        metadata={
            "program_id": str(program_id),
            "category": payload.category,
            "severity": payload.severity,
        },
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,program_id,booking_id,reporter_user_id,category,severity,"
            "description,state,resolution_note,created_at,resolved_at "
            "FROM travel_program_incidents WHERE id=:id"
        ),
        {"id": incident_id},
    )
    return IncidentResponse.model_validate(dict(result.mappings().one()))


@admin_router.get(
    "/programs/incidents",
    response_model=list[IncidentResponse],
    operation_id="listProgramIncidents",
)
async def list_program_incidents(
    session: SessionDep,
    current_user: CurrentUserDep,
    state: str = Query(default="pending", pattern=r"^(pending|in_review|resolved|dismissed)$"),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[IncidentResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT id,program_id,booking_id,reporter_user_id,category,severity,"
            "description,state,resolution_note,created_at,resolved_at "
            "FROM travel_program_incidents WHERE state=:state "
            "ORDER BY CASE severity WHEN 'critical' THEN 4 WHEN 'high' THEN 3 "
            "WHEN 'medium' THEN 2 ELSE 1 END DESC,created_at,id LIMIT :limit"
        ),
        {"state": state, "limit": limit},
    )
    return [IncidentResponse.model_validate(dict(row)) for row in result.mappings()]


@admin_router.post(
    "/programs/incidents/{incident_id}/resolve",
    response_model=IncidentResponse,
    operation_id="resolveProgramIncident",
)
async def resolve_program_incident(
    incident_id: UUID,
    payload: IncidentResolution,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> IncidentResponse:
    _require_reviewer(current_user)
    resolved_at_sql = "now()" if payload.state in {"resolved", "dismissed"} else "NULL"
    result = await session.execute(
        text(
            "UPDATE travel_program_incidents SET state=:state,"
            "assigned_to_user_id=:reviewer,resolution_note=:resolution_note,"
            f"resolved_at={resolved_at_sql} WHERE id=:incident_id RETURNING "
            "id,program_id,booking_id,reporter_user_id,category,severity,"
            "description,state,resolution_note,created_at,resolved_at"
        ),
        {
            "state": payload.state,
            "reviewer": current_user.id,
            "resolution_note": payload.resolution_note,
            "incident_id": incident_id,
        },
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PROGRAM_INCIDENT_NOT_FOUND",
            message="Program incident not found.",
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=row["reporter_user_id"],
        action="program.incident_moderated",
        target_type="travel_program_incident",
        target_id=incident_id,
        metadata={"state": payload.state},
    )
    await session.commit()
    return IncidentResponse.model_validate(dict(row))


@me_router.get(
    "/partner/program-summary",
    response_model=PartnerSummaryResponse,
    operation_id="getMyPartnerProgramSummary",
)
async def partner_program_summary(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PartnerSummaryResponse:
    await _require_current_operator(session, current_user)
    result = await session.execute(
        text(
            "SELECT "
            "(SELECT COUNT(*) FROM travel_programs "
            " WHERE operator_user_id=:operator_user_id) AS program_count,"
            "(SELECT COUNT(*) FROM travel_programs "
            " WHERE operator_user_id=:operator_user_id "
            " AND state='published') AS published_program_count,"
            "(SELECT COUNT(*) FROM travel_program_leads l "
            " JOIN travel_programs p ON p.id=l.program_id "
            " WHERE p.operator_user_id=:operator_user_id "
            " AND l.state='new') AS new_lead_count,"
            "(SELECT COUNT(*) FROM travel_program_bookings b "
            " JOIN travel_programs p ON p.id=b.program_id "
            " WHERE p.operator_user_id=:operator_user_id "
            " AND b.status='confirmed') AS confirmed_booking_count,"
            "(SELECT COALESCE(SUM(b.total_minor),0) "
            " FROM travel_program_bookings b "
            " JOIN travel_programs p ON p.id=b.program_id "
            " WHERE p.operator_user_id=:operator_user_id "
            " AND b.status='confirmed') AS gross_booking_value_minor"
        ),
        {"operator_user_id": current_user.id},
    )
    return PartnerSummaryResponse.model_validate(dict(result.mappings().one()))


@me_router.delete(
    "/programs/{program_id}",
    status_code=204,
    operation_id="archiveMyTravelProgram",
)
async def archive_program(
    program_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _require_current_operator(session, current_user)
    program = await _load_program(
        session,
        program_id,
        operator_user_id=current_user.id,
        for_update=True,
    )
    active_booking_result = await session.execute(
        text(
            "SELECT 1 FROM travel_program_bookings WHERE program_id=:program_id "
            "AND (status IN ('confirmed','cancellation_pending') "
            "OR (status='pending_payment' AND payment_expires_at>now())) LIMIT 1"
        ),
        {"program_id": program_id},
    )
    if active_booking_result.scalar_one_or_none() is not None:
        raise ApiError(
            status_code=409,
            code="PROGRAM_ACTIVE_BOOKINGS",
            message="Travel program with active bookings cannot be archived.",
        )
    await session.execute(
        text("UPDATE travel_programs SET state='archived',updated_at=now() WHERE id=:program_id"),
        {"program_id": program_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="program.archived",
        target_type="travel_program",
        target_id=program_id,
        metadata={"previous_state": program["state"]},
    )
    await session.commit()
    return Response(status_code=204)
