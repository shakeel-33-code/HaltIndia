from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.payments.dependencies import PaymentProviderDep
from nomadgrid.payments.provider import PaymentProviderError
from nomadgrid.payments.service import provider_error
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/billing", tags=["subscription-billing"])
me_router = APIRouter(prefix="/v1/me/billing", tags=["subscription-billing"])
admin_router = APIRouter(prefix="/v1/admin/billing", tags=["admin-subscription-billing"])


class PlanState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class ProfileState(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCEL_AT_PERIOD_END = "cancel_at_period_end"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ProfessionalPlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    price_minor: int = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    period_days: int = Field(ge=1, le=730)
    entitlements: dict[str, object] = Field(default_factory=dict)


class ProfessionalPlanResponse(ProfessionalPlanCreate):
    id: UUID
    state: PlanState
    created_at: datetime


class PlanStateUpdate(BaseModel):
    state: PlanState


class BillingProfileResponse(BaseModel):
    id: UUID
    subject_type: str
    user_id: UUID | None
    membership_subscription_id: UUID | None
    organization_id: UUID | None
    professional_plan_id: UUID | None
    price_minor: int
    currency: str
    period_days: int
    entitlements: dict[str, object]
    state: ProfileState
    current_period_start: datetime | None
    current_period_end: datetime | None
    next_invoice_at: datetime | None
    grace_until: datetime | None
    cancelled_at: datetime | None


class InvoiceResponse(BaseModel):
    id: UUID
    profile_id: UUID
    period_start: datetime
    period_end: datetime
    amount_minor: int
    currency: str
    state: str
    due_at: datetime
    paid_at: datetime | None


class CheckoutResponse(BaseModel):
    id: UUID
    invoice_id: UUID
    provider: str
    provider_order_id: str
    amount_minor: int
    currency: str
    status: str
    checkout_key_id: str


class CheckoutVerification(BaseModel):
    provider_payment_id: str = Field(min_length=1, max_length=160)
    provider_signature: str = Field(min_length=1, max_length=500)


class LifecycleScanResponse(BaseModel):
    invoices_created: int
    profiles_past_due: int
    profiles_expired: int


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403, code="ADMIN_REQUIRED", message="Administrator role required.")


async def _load_profile(session: SessionDep, profile_id: UUID) -> dict[str, object]:
    result = await session.execute(
        text("SELECT * FROM subscription_billing_profiles WHERE id=:id"), {"id": profile_id}
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BILLING_PROFILE_NOT_FOUND", message="Subscription billing profile not found.")
    return dict(row)


async def _authorize_profile(
    session: SessionDep, profile: dict[str, object], user_id: UUID
) -> None:
    if profile["subject_type"] == "traveller_membership":
        if profile["user_id"] != user_id:
            raise ApiError(status_code=404, code="BILLING_PROFILE_NOT_FOUND", message="Subscription billing profile not found.")
        return
    result = await session.execute(
        text(
            "SELECT 1 FROM host_organizations o JOIN host_organization_members m ON m.organization_id=o.id "
            "WHERE o.id=:org AND m.user_id=:uid AND m.state='active' AND m.role IN ('owner','admin','finance')"
        ),
        {"org": profile["organization_id"], "uid": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="BILLING_PROFILE_NOT_FOUND", message="Subscription billing profile not found.")


@public_router.get("/professional-plans", response_model=list[ProfessionalPlanResponse], operation_id="listProfessionalSubscriptionPlans")
async def list_professional_plans(session: SessionDep) -> list[ProfessionalPlanResponse]:
    rows = await session.execute(
        text(
            "SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at "
            "FROM professional_subscription_plans WHERE state='active' ORDER BY price_minor,code"
        )
    )
    return [ProfessionalPlanResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@admin_router.post("/professional-plans", response_model=ProfessionalPlanResponse, status_code=201, operation_id="createProfessionalSubscriptionPlan")
async def create_professional_plan(
    payload: ProfessionalPlanCreate, session: SessionDep, current_user: CurrentUserDep
) -> ProfessionalPlanResponse:
    _require_admin(current_user)
    plan_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO professional_subscription_plans "
                "(id,code,name,description,price_minor,currency,period_days,entitlements,created_by_user_id) "
                "VALUES (:id,:code,:name,:description,:price,:currency,:days,CAST(:entitlements AS jsonb),:uid)"
            ),
            {
                "id": plan_id,
                "code": payload.code,
                "name": payload.name,
                "description": payload.description,
                "price": payload.price_minor,
                "currency": payload.currency,
                "days": payload.period_days,
                "entitlements": json.dumps(payload.entitlements, separators=(",", ":"), sort_keys=True),
                "uid": current_user.id,
            },
        )
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(status_code=409, code="PROFESSIONAL_PLAN_EXISTS", message="Professional subscription plan code already exists.") from exc
    await session.commit()
    row = await session.execute(
        text("SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at FROM professional_subscription_plans WHERE id=:id"),
        {"id": plan_id},
    )
    return ProfessionalPlanResponse.model_validate(dict(row.mappings().one()))


@admin_router.patch("/professional-plans/{plan_id}/state", response_model=ProfessionalPlanResponse, operation_id="updateProfessionalSubscriptionPlanState")
async def update_professional_plan_state(
    plan_id: UUID,
    payload: PlanStateUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProfessionalPlanResponse:
    _require_admin(current_user)
    updated = await session.execute(
        text("UPDATE professional_subscription_plans SET state=:state,updated_at=now() WHERE id=:id RETURNING id"),
        {"state": payload.state.value, "id": plan_id},
    )
    if updated.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="PROFESSIONAL_PLAN_NOT_FOUND", message="Professional subscription plan not found.")
    await session.commit()
    row = await session.execute(
        text("SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at FROM professional_subscription_plans WHERE id=:id"),
        {"id": plan_id},
    )
    return ProfessionalPlanResponse.model_validate(dict(row.mappings().one()))


@me_router.post("/membership/enable-renewal", response_model=BillingProfileResponse, status_code=201, operation_id="enableMyMembershipRenewal")
async def enable_membership_renewal(
    session: SessionDep, current_user: CurrentUserDep
) -> BillingProfileResponse:
    existing = await session.execute(
        text("SELECT * FROM subscription_billing_profiles WHERE subject_type='traveller_membership' AND user_id=:uid"),
        {"uid": current_user.id},
    )
    row = existing.mappings().one_or_none()
    if row is not None:
        return BillingProfileResponse.model_validate(dict(row))
    membership = await session.execute(
        text(
            "SELECT s.id,s.starts_at,s.current_period_end,s.state,p.price_minor,p.currency,p.period_days,p.entitlements "
            "FROM membership_subscriptions s JOIN membership_plans p ON p.id=s.plan_id "
            "WHERE s.user_id=:uid AND s.state IN ('active','cancel_at_period_end') ORDER BY s.created_at DESC LIMIT 1"
        ),
        {"uid": current_user.id},
    )
    sub = membership.mappings().one_or_none()
    if sub is None or sub["current_period_end"] is None:
        raise ApiError(status_code=409, code="MEMBERSHIP_NOT_ACTIVE", message="An active paid membership is required before recurring renewal can be enabled.")
    profile_id = uuid4()
    profile_state = "cancel_at_period_end" if sub["state"] == "cancel_at_period_end" else "active"
    await session.execute(
        text(
            "INSERT INTO subscription_billing_profiles "
            "(id,subject_type,user_id,membership_subscription_id,price_minor,currency,period_days,entitlements,state,"
            "current_period_start,current_period_end,next_invoice_at) VALUES "
            "(:id,'traveller_membership',:uid,:sub,:price,:currency,:days,CAST(:entitlements AS jsonb),:state,"
            ":start,:end,:next)"
        ),
        {
            "id": profile_id,
            "uid": current_user.id,
            "sub": sub["id"],
            "price": sub["price_minor"],
            "currency": sub["currency"],
            "days": sub["period_days"],
            "entitlements": json.dumps(sub["entitlements"] if isinstance(sub["entitlements"], dict) else {}, separators=(",", ":"), sort_keys=True),
            "state": profile_state,
            "start": sub["starts_at"],
            "end": sub["current_period_end"],
            "next": sub["current_period_end"] if profile_state == "active" else None,
        },
    )
    await session.execute(
        text("INSERT INTO subscription_billing_events (id,profile_id,actor_user_id,event_type) VALUES (:id,:profile,:actor,'renewal_enabled')"),
        {"id": uuid4(), "profile": profile_id, "actor": current_user.id},
    )
    await session.commit()
    return BillingProfileResponse.model_validate(await _load_profile(session, profile_id))


@me_router.post("/professional/organizations/{organization_id}/plans/{plan_code}", response_model=BillingProfileResponse, status_code=201, operation_id="startProfessionalSubscription")
async def start_professional_subscription(
    organization_id: UUID,
    plan_code: str,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> BillingProfileResponse:
    access = await session.execute(
        text(
            "SELECT 1 FROM host_organization_members WHERE organization_id=:org AND user_id=:uid "
            "AND state='active' AND role IN ('owner','admin','finance')"
        ),
        {"org": organization_id, "uid": current_user.id},
    )
    if access.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="HOST_ORGANIZATION_NOT_FOUND", message="Professional-host organization not found.")
    existing = await session.execute(
        text("SELECT * FROM subscription_billing_profiles WHERE organization_id=:org"), {"org": organization_id}
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return BillingProfileResponse.model_validate(dict(existing_row))
    plan_result = await session.execute(
        text("SELECT * FROM professional_subscription_plans WHERE code=:code AND state='active'"),
        {"code": plan_code},
    )
    plan = plan_result.mappings().one_or_none()
    if plan is None:
        raise ApiError(status_code=404, code="PROFESSIONAL_PLAN_NOT_FOUND", message="Active professional subscription plan not found.")
    now = datetime.now(UTC)
    profile_id = uuid4()
    invoice_id = uuid4()
    period_end = now + timedelta(days=int(plan["period_days"]))
    await session.execute(
        text(
            "INSERT INTO subscription_billing_profiles "
            "(id,subject_type,organization_id,professional_plan_id,price_minor,currency,period_days,entitlements,state) "
            "VALUES (:id,'professional_host',:org,:plan,:price,:currency,:days,CAST(:entitlements AS jsonb),'pending_payment')"
        ),
        {
            "id": profile_id,
            "org": organization_id,
            "plan": plan["id"],
            "price": plan["price_minor"],
            "currency": plan["currency"],
            "days": plan["period_days"],
            "entitlements": json.dumps(plan["entitlements"] if isinstance(plan["entitlements"], dict) else {}, separators=(",", ":"), sort_keys=True),
        },
    )
    await session.execute(
        text(
            "INSERT INTO subscription_invoices (id,profile_id,period_start,period_end,amount_minor,currency,due_at) "
            "VALUES (:id,:profile,:start,:end,:amount,:currency,:due)"
        ),
        {"id": invoice_id, "profile": profile_id, "start": now, "end": period_end, "amount": plan["price_minor"], "currency": plan["currency"], "due": now},
    )
    await session.execute(
        text("INSERT INTO subscription_billing_events (id,profile_id,actor_user_id,event_type,invoice_id) VALUES (:id,:profile,:actor,'professional_subscription_started',:invoice)"),
        {"id": uuid4(), "profile": profile_id, "actor": current_user.id, "invoice": invoice_id},
    )
    await session.commit()
    return BillingProfileResponse.model_validate(await _load_profile(session, profile_id))


@me_router.get("/profiles", response_model=list[BillingProfileResponse], operation_id="listMyBillingProfiles")
async def list_profiles(session: SessionDep, current_user: CurrentUserDep) -> list[BillingProfileResponse]:
    rows = await session.execute(
        text(
            "SELECT DISTINCT p.* FROM subscription_billing_profiles p "
            "LEFT JOIN host_organization_members m ON m.organization_id=p.organization_id AND m.user_id=:uid AND m.state='active' "
            "WHERE p.user_id=:uid OR m.user_id=:uid ORDER BY p.created_at DESC,p.id DESC"
        ),
        {"uid": current_user.id},
    )
    return [BillingProfileResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@me_router.get("/profiles/{profile_id}/invoices", response_model=list[InvoiceResponse], operation_id="listMySubscriptionInvoices")
async def list_invoices(
    profile_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[InvoiceResponse]:
    profile = await _load_profile(session, profile_id)
    await _authorize_profile(session, profile, current_user.id)
    rows = await session.execute(
        text("SELECT id,profile_id,period_start,period_end,amount_minor,currency,state,due_at,paid_at FROM subscription_invoices WHERE profile_id=:profile ORDER BY period_start DESC,id DESC"),
        {"profile": profile_id},
    )
    return [InvoiceResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@me_router.post("/invoices/{invoice_id}/checkout", response_model=CheckoutResponse, status_code=201, operation_id="createMySubscriptionInvoiceCheckout")
async def create_invoice_checkout(
    invoice_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> CheckoutResponse:
    existing = await session.execute(
        text("SELECT * FROM subscription_checkout_orders WHERE user_id=:uid AND idempotency_key=:key"),
        {"uid": current_user.id, "key": idempotency_key},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return CheckoutResponse(
            id=existing_row["id"], invoice_id=existing_row["invoice_id"], provider=str(existing_row["provider"]),
            provider_order_id=str(existing_row["provider_order_id"]), amount_minor=int(existing_row["amount_minor"]),
            currency=str(existing_row["currency"]), status=str(existing_row["status"]), checkout_key_id=provider.checkout_key_id,
        )
    invoice_result = await session.execute(
        text(
            "SELECT i.*,p.subject_type,p.user_id,p.organization_id FROM subscription_invoices i "
            "JOIN subscription_billing_profiles p ON p.id=i.profile_id WHERE i.id=:id FOR UPDATE OF i"
        ),
        {"id": invoice_id},
    )
    invoice = invoice_result.mappings().one_or_none()
    if invoice is None:
        raise ApiError(status_code=404, code="SUBSCRIPTION_INVOICE_NOT_FOUND", message="Subscription invoice not found.")
    profile = await _load_profile(session, invoice["profile_id"])
    await _authorize_profile(session, profile, current_user.id)
    if invoice["state"] == "paid":
        raise ApiError(status_code=409, code="SUBSCRIPTION_INVOICE_PAID", message="Subscription invoice is already paid.")
    checkout_id = uuid4()
    try:
        order = await provider.create_order(
            amount_minor=int(invoice["amount_minor"]),
            currency=str(invoice["currency"]),
            receipt=f"ng-sub-{checkout_id.hex}",
            notes={"subscription_invoice_id": str(invoice_id), "billing_profile_id": str(invoice["profile_id"])},
        )
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    if order.amount_minor != int(invoice["amount_minor"]) or order.currency != str(invoice["currency"]):
        raise ApiError(status_code=502, code="SUBSCRIPTION_PROVIDER_ORDER_MISMATCH", message="Payment provider returned unexpected subscription money fields.")
    await session.execute(
        text(
            "INSERT INTO subscription_checkout_orders "
            "(id,invoice_id,user_id,provider,provider_order_id,amount_minor,currency,idempotency_key) "
            "VALUES (:id,:invoice,:uid,:provider,:order,:amount,:currency,:key)"
        ),
        {"id": checkout_id, "invoice": invoice_id, "uid": current_user.id, "provider": provider.name, "order": order.id, "amount": invoice["amount_minor"], "currency": invoice["currency"], "key": idempotency_key},
    )
    await session.execute(text("UPDATE subscription_invoices SET state='checkout_created',updated_at=now() WHERE id=:id"), {"id": invoice_id})
    await session.commit()
    return CheckoutResponse(
        id=checkout_id,
        invoice_id=invoice_id,
        provider=provider.name,
        provider_order_id=order.id,
        amount_minor=int(invoice["amount_minor"]),
        currency=str(invoice["currency"]),
        status="created",
        checkout_key_id=provider.checkout_key_id,
    )


@me_router.post("/checkouts/{checkout_id}/verify", response_model=BillingProfileResponse, operation_id="verifyMySubscriptionCheckout")
async def verify_checkout(
    checkout_id: UUID,
    payload: CheckoutVerification,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> BillingProfileResponse:
    result = await session.execute(
        text(
            "SELECT c.*,i.profile_id,i.period_start,i.period_end,i.state AS invoice_state,p.subject_type,p.membership_subscription_id "
            "FROM subscription_checkout_orders c JOIN subscription_invoices i ON i.id=c.invoice_id "
            "JOIN subscription_billing_profiles p ON p.id=i.profile_id "
            "WHERE c.id=:id AND c.user_id=:uid FOR UPDATE OF c,i,p"
        ),
        {"id": checkout_id, "uid": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="SUBSCRIPTION_CHECKOUT_NOT_FOUND", message="Subscription checkout not found.")
    if row["status"] == "paid":
        return BillingProfileResponse.model_validate(await _load_profile(session, row["profile_id"]))
    if row["provider"] != provider.name:
        raise ApiError(status_code=409, code="PAYMENT_PROVIDER_MISMATCH", message="Subscription checkout belongs to another provider.")
    if not provider.verify_checkout_signature(order_id=str(row["provider_order_id"]), payment_id=payload.provider_payment_id, signature=payload.provider_signature):
        raise ApiError(status_code=400, code="PAYMENT_SIGNATURE_INVALID", message="Subscription checkout signature is invalid.")
    try:
        payment = await provider.fetch_payment(payload.provider_payment_id)
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    if payment.status != "captured" or payment.order_id != str(row["provider_order_id"]):
        raise ApiError(status_code=409, code="SUBSCRIPTION_PAYMENT_NOT_CAPTURED", message="Subscription payment is not captured for this order.")
    if payment.amount_minor != int(row["amount_minor"]) or payment.currency != str(row["currency"]):
        raise ApiError(status_code=409, code="SUBSCRIPTION_PAYMENT_MISMATCH", message="Captured subscription payment does not match the invoice.")
    now = datetime.now(UTC)
    await session.execute(
        text("UPDATE subscription_checkout_orders SET status='paid',provider_payment_id=:payment,paid_at=:now,updated_at=:now WHERE id=:id"),
        {"payment": payment.id, "now": now, "id": checkout_id},
    )
    await session.execute(
        text("UPDATE subscription_invoices SET state='paid',paid_at=:now,updated_at=:now WHERE id=:id"),
        {"now": now, "id": row["invoice_id"]},
    )
    await session.execute(
        text(
            "UPDATE subscription_billing_profiles SET state='active',current_period_start=:start,current_period_end=:end,"
            "next_invoice_at=:end,grace_until=NULL,updated_at=:now WHERE id=:profile"
        ),
        {"start": row["period_start"], "end": row["period_end"], "now": now, "profile": row["profile_id"]},
    )
    if row["subject_type"] == "traveller_membership" and row["membership_subscription_id"] is not None:
        await session.execute(
            text(
                "UPDATE membership_subscriptions SET state='active',current_period_end=:end,"
                "cancelled_at=NULL,updated_at=:now WHERE id=:id"
            ),
            {"end": row["period_end"], "now": now, "id": row["membership_subscription_id"]},
        )
    await session.execute(
        text("INSERT INTO subscription_billing_events (id,profile_id,actor_user_id,event_type,invoice_id,metadata) VALUES (:id,:profile,:actor,'invoice_paid',:invoice,CAST(:metadata AS jsonb))"),
        {"id": uuid4(), "profile": row["profile_id"], "actor": current_user.id, "invoice": row["invoice_id"], "metadata": json.dumps({"provider_payment_id": payment.id})},
    )
    await session.commit()
    return BillingProfileResponse.model_validate(await _load_profile(session, row["profile_id"]))


@me_router.post("/profiles/{profile_id}/cancel-at-period-end", response_model=BillingProfileResponse, operation_id="cancelMyBillingProfileAtPeriodEnd")
async def cancel_at_period_end(
    profile_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> BillingProfileResponse:
    profile = await _load_profile(session, profile_id)
    await _authorize_profile(session, profile, current_user.id)
    if profile["state"] not in {"active", "past_due"}:
        raise ApiError(status_code=409, code="BILLING_PROFILE_NOT_ACTIVE", message="Only an active or past-due profile can be cancelled at period end.")
    await session.execute(
        text("UPDATE subscription_billing_profiles SET state='cancel_at_period_end',next_invoice_at=NULL,cancelled_at=now(),updated_at=now() WHERE id=:id"),
        {"id": profile_id},
    )
    if profile["subject_type"] == "traveller_membership" and profile["membership_subscription_id"] is not None:
        await session.execute(
            text("UPDATE membership_subscriptions SET state='cancel_at_period_end',cancelled_at=now(),updated_at=now() WHERE id=:id AND state='active'"),
            {"id": profile["membership_subscription_id"]},
        )
    await session.execute(
        text("INSERT INTO subscription_billing_events (id,profile_id,actor_user_id,event_type) VALUES (:id,:profile,:actor,'cancel_at_period_end')"),
        {"id": uuid4(), "profile": profile_id, "actor": current_user.id},
    )
    await session.commit()
    return BillingProfileResponse.model_validate(await _load_profile(session, profile_id))


@admin_router.post("/scan", response_model=LifecycleScanResponse, operation_id="scanSubscriptionBillingLifecycle")
async def scan_lifecycle(session: SessionDep, current_user: CurrentUserDep) -> LifecycleScanResponse:
    _require_admin(current_user)
    due_profiles = await session.execute(
        text(
            "SELECT id,current_period_end,period_days,price_minor,currency FROM subscription_billing_profiles "
            "WHERE state='active' AND next_invoice_at IS NOT NULL AND next_invoice_at<=now()"
        )
    )
    invoices_created = 0
    for profile in due_profiles.mappings().all():
        start = profile["current_period_end"]
        if start is None:
            continue
        end = start + timedelta(days=int(profile["period_days"]))
        invoice_id = uuid4()
        inserted = await session.execute(
            text(
                "INSERT INTO subscription_invoices (id,profile_id,period_start,period_end,amount_minor,currency,due_at) "
                "VALUES (:id,:profile,:start,:end,:amount,:currency,:due) "
                "ON CONFLICT (profile_id,period_start) DO NOTHING RETURNING id"
            ),
            {"id": invoice_id, "profile": profile["id"], "start": start, "end": end, "amount": profile["price_minor"], "currency": profile["currency"], "due": start},
        )
        if inserted.scalar_one_or_none() is not None:
            invoices_created += 1
            await session.execute(
                text("UPDATE subscription_billing_profiles SET next_invoice_at=NULL,updated_at=now() WHERE id=:id"),
                {"id": profile["id"]},
            )
    past_due = await session.execute(
        text(
            "UPDATE subscription_billing_profiles p SET state='past_due',grace_until=i.due_at+interval '7 days',updated_at=now() "
            "FROM subscription_invoices i WHERE i.profile_id=p.id AND i.state IN ('due','checkout_created','failed') "
            "AND i.due_at<now() AND p.state='active' RETURNING p.id"
        )
    )
    past_due_ids = list(past_due.scalars().all())
    expired = await session.execute(
        text(
            "UPDATE subscription_billing_profiles SET state='expired',updated_at=now() "
            "WHERE state='past_due' AND grace_until IS NOT NULL AND grace_until<=now() RETURNING id,membership_subscription_id"
        )
    )
    expired_rows = expired.mappings().all()
    for item in expired_rows:
        if item["membership_subscription_id"] is not None:
            await session.execute(
                text("UPDATE membership_subscriptions SET state='expired',updated_at=now() WHERE id=:id"),
                {"id": item["membership_subscription_id"]},
            )
    cancelled = await session.execute(
        text(
            "UPDATE subscription_billing_profiles SET state='cancelled',updated_at=now() "
            "WHERE state='cancel_at_period_end' AND current_period_end IS NOT NULL AND current_period_end<=now() RETURNING id,membership_subscription_id"
        )
    )
    for item in cancelled.mappings().all():
        if item["membership_subscription_id"] is not None:
            await session.execute(
                text("UPDATE membership_subscriptions SET state='cancelled',updated_at=now() WHERE id=:id"),
                {"id": item["membership_subscription_id"]},
            )
    await session.commit()
    return LifecycleScanResponse(
        invoices_created=invoices_created,
        profiles_past_due=len(past_due_ids),
        profiles_expired=len(expired_rows),
    )


@admin_router.get("/invoices", response_model=list[InvoiceResponse], operation_id="listSubscriptionInvoices")
async def admin_list_invoices(
    session: SessionDep,
    current_user: CurrentUserDep,
    state: str | None = Query(default=None),
) -> list[InvoiceResponse]:
    _require_admin(current_user)
    if state:
        rows = await session.execute(
            text("SELECT id,profile_id,period_start,period_end,amount_minor,currency,state,due_at,paid_at FROM subscription_invoices WHERE state=:state ORDER BY due_at,id"),
            {"state": state},
        )
    else:
        rows = await session.execute(
            text("SELECT id,profile_id,period_start,period_end,amount_minor,currency,state,due_at,paid_at FROM subscription_invoices ORDER BY due_at DESC,id DESC LIMIT 1000")
        )
    return [InvoiceResponse.model_validate(dict(row)) for row in rows.mappings().all()]
