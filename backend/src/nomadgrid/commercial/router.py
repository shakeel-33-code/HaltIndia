from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.commercial.dependencies import PayoutProviderDep
from nomadgrid.commercial.service import (
    CommercialSnapshot,
    confirm_manual_payout,
    create_settlement_run,
    get_or_create_booking_commercial_snapshot,
    refresh_available_earnings,
)
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

me_router = APIRouter(prefix="/v1/me", tags=["commercial"])
host_router = APIRouter(prefix="/v1/me/host/finance", tags=["host-finance"])
admin_router = APIRouter(prefix="/v1/admin/commercial", tags=["admin-commercial"])


class CommercialQuoteResponse(BaseModel):
    booking_id: UUID
    policy_revision_id: UUID
    resource_type: str
    currency: str
    base_amount_minor: int
    traveller_fee_minor: int
    tax_minor: int
    total_minor: int
    refund_percent_after_cutoff: int
    refund_percent_after_start: int


class PolicyCreate(BaseModel):
    corridor_id: UUID | None = None
    resource_type: str = Field(pattern="^(parking|stay)$")
    version: int = Field(ge=1)
    traveller_fee_bps: int = Field(default=0, ge=0, le=10_000)
    supplier_fee_bps: int = Field(default=0, ge=0, le=10_000)
    tax_bps: int = Field(default=0, ge=0, le=10_000)
    free_cancellation_hours_before: int = Field(default=24, ge=0, le=8760)
    refund_percent_after_cutoff: int = Field(default=100, ge=0, le=100)
    refund_percent_after_start: int = Field(default=0, ge=0, le=100)
    settlement_hold_hours: int = Field(default=24, ge=0, le=8760)
    effective_at: datetime | None = None


class PolicyResponse(PolicyCreate):
    id: UUID
    state: str
    created_at: datetime


class FinancialAccountUpdate(BaseModel):
    destination_reference: str = Field(min_length=3, max_length=240)


class FinancialAccountResponse(BaseModel):
    supplier_user_id: UUID
    payout_mode: str
    state: str
    destination_reference: str | None
    verified_at: datetime | None


class EarningsResponse(BaseModel):
    booking_id: UUID
    currency: str
    earned_minor: int
    refunded_minor: int
    available_minor: int
    available_at: datetime
    state: str


class SettlementRunResponse(BaseModel):
    id: UUID
    payout_count: int
    item_count: int


class PayoutConfirm(BaseModel):
    external_reference: str = Field(min_length=3, max_length=240)


class PayoutResponse(BaseModel):
    id: UUID
    settlement_run_id: UUID
    supplier_user_id: UUID
    currency: str
    amount_minor: int
    status: str
    instruction_reference: str
    external_reference: str | None


class DisputeCreate(BaseModel):
    booking_id: UUID
    payment_transaction_id: UUID
    provider_dispute_id: str = Field(min_length=3, max_length=160)
    amount_minor: int = Field(ge=1)
    currency: str = Field(pattern="^[A-Z]{3}$")
    state: str = Field(pattern="^(opened|evidence_required|submitted|won|lost|expired)$")


class InvoiceCreate(BaseModel):
    booking_id: UUID
    document_type: str = Field(pattern="^(invoice|credit_note)$")
    document_number: str = Field(min_length=3, max_length=80)
    related_document_id: UUID | None = None


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403, code="ADMIN_REQUIRED", message="Admin role required.")


def _require_host(user: CurrentUserDep) -> None:
    if UserRole.HOST not in user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


def _quote(snapshot: CommercialSnapshot) -> CommercialQuoteResponse:
    return CommercialQuoteResponse(
        booking_id=snapshot.booking_id,
        policy_revision_id=snapshot.policy_revision_id,
        resource_type=snapshot.resource_type,
        currency=snapshot.currency,
        base_amount_minor=snapshot.base_amount_minor,
        traveller_fee_minor=snapshot.traveller_fee_minor,
        tax_minor=snapshot.tax_minor,
        total_minor=snapshot.gross_collected_minor,
        refund_percent_after_cutoff=snapshot.refund_percent_after_cutoff,
        refund_percent_after_start=snapshot.refund_percent_after_start,
    )


@me_router.get(
    "/bookings/{booking_id}/commercial-quote",
    response_model=CommercialQuoteResponse,
    operation_id="getMyBookingCommercialQuote",
)
async def commercial_quote(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommercialQuoteResponse:
    snapshot = await get_or_create_booking_commercial_snapshot(
        session,
        booking_id=booking_id,
        traveller_user_id=current_user.id,
    )
    await session.commit()
    return _quote(snapshot)


@admin_router.post(
    "/policies",
    response_model=PolicyResponse,
    status_code=201,
    operation_id="createCommercialPolicyRevision",
)
async def create_policy(
    payload: PolicyCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PolicyResponse:
    _require_admin(current_user)
    policy_id = uuid4()
    if payload.corridor_id is None:
        await session.execute(
            text(
                "UPDATE commercial_policy_revisions SET state='retired' "
                "WHERE corridor_id IS NULL AND resource_type=:resource_type AND state='approved'"
            ),
            {"resource_type": payload.resource_type},
        )
    else:
        corridor = await session.execute(
            text("SELECT id FROM pilot_corridors WHERE id=:id"), {"id": payload.corridor_id}
        )
        if corridor.scalar_one_or_none() is None:
            raise ApiError(
                status_code=404,
                code="PILOT_CORRIDOR_NOT_FOUND",
                message="Pilot corridor not found.",
            )
        await session.execute(
            text(
                "UPDATE commercial_policy_revisions SET state='retired' "
                "WHERE corridor_id=:corridor_id AND resource_type=:resource_type "
                "AND state='approved'"
            ),
            {"corridor_id": payload.corridor_id, "resource_type": payload.resource_type},
        )
    await session.execute(
        text(
            "INSERT INTO commercial_policy_revisions "
            "(id,corridor_id,resource_type,version,state,traveller_fee_bps,supplier_fee_bps,"
            "tax_bps,free_cancellation_hours_before,refund_percent_after_cutoff,"
            "refund_percent_after_start,settlement_hold_hours,effective_at,created_by_user_id) "
            "VALUES (:id,:corridor_id,:resource_type,:version,'approved',:traveller_fee_bps,"
            ":supplier_fee_bps,:tax_bps,:free_hours,:after_cutoff,:after_start,:hold_hours,"
            "COALESCE(:effective_at,now()),:user_id)"
        ),
        {
            "id": policy_id,
            "corridor_id": payload.corridor_id,
            "resource_type": payload.resource_type,
            "version": payload.version,
            "traveller_fee_bps": payload.traveller_fee_bps,
            "supplier_fee_bps": payload.supplier_fee_bps,
            "tax_bps": payload.tax_bps,
            "free_hours": payload.free_cancellation_hours_before,
            "after_cutoff": payload.refund_percent_after_cutoff,
            "after_start": payload.refund_percent_after_start,
            "hold_hours": payload.settlement_hold_hours,
            "effective_at": payload.effective_at,
            "user_id": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action="commercial.policy_approved",
        target_type="commercial_policy_revision",
        target_id=policy_id,
        metadata={"resource_type": payload.resource_type},
    )
    await session.commit()
    row = await session.execute(
        text("SELECT * FROM commercial_policy_revisions WHERE id=:id"), {"id": policy_id}
    )
    return PolicyResponse.model_validate(dict(row.mappings().one()))


@admin_router.get(
    "/policies",
    response_model=list[PolicyResponse],
    operation_id="listCommercialPolicyRevisions",
)
async def list_policies(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[PolicyResponse]:
    _require_admin(current_user)
    rows = await session.execute(
        text(
            "SELECT * FROM commercial_policy_revisions "
            "ORDER BY resource_type,corridor_id NULLS FIRST,version DESC,created_at DESC"
        )
    )
    return [PolicyResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@host_router.put(
    "/account",
    response_model=FinancialAccountResponse,
    operation_id="upsertMyHostFinancialAccount",
)
async def upsert_financial_account(
    payload: FinancialAccountUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FinancialAccountResponse:
    _require_host(current_user)
    await session.execute(
        text(
            "INSERT INTO supplier_financial_accounts "
            "(supplier_user_id,payout_mode,state,destination_reference) "
            "VALUES (:user_id,'manual_external','pending',:destination_reference) "
            "ON CONFLICT (supplier_user_id) DO UPDATE SET "
            "destination_reference=EXCLUDED.destination_reference,"
            "state='pending',verified_by_user_id=NULL,verified_at=NULL,updated_at=now()"
        ),
        {"user_id": current_user.id, "destination_reference": payload.destination_reference},
    )
    await session.commit()
    row = await session.execute(
        text("SELECT * FROM supplier_financial_accounts WHERE supplier_user_id=:user_id"),
        {"user_id": current_user.id},
    )
    return FinancialAccountResponse.model_validate(dict(row.mappings().one()))


@admin_router.post(
    "/suppliers/{supplier_user_id}/verify",
    response_model=FinancialAccountResponse,
    operation_id="verifySupplierFinancialAccount",
)
async def verify_supplier_account(
    supplier_user_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FinancialAccountResponse:
    _require_admin(current_user)
    result = await session.execute(
        text(
            "UPDATE supplier_financial_accounts SET state='verified',verified_by_user_id=:admin_id,"
            "verified_at=now(),updated_at=now() WHERE supplier_user_id=:supplier_user_id "
            "AND destination_reference IS NOT NULL RETURNING *"
        ),
        {"admin_id": current_user.id, "supplier_user_id": supplier_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="SUPPLIER_FINANCIAL_ACCOUNT_NOT_FOUND",
            message="Supplier financial account is not ready for verification.",
        )
    await session.commit()
    return FinancialAccountResponse.model_validate(dict(row))


@host_router.get(
    "/earnings",
    response_model=list[EarningsResponse],
    operation_id="listMyHostEarnings",
)
async def list_earnings(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[EarningsResponse]:
    _require_host(current_user)
    await refresh_available_earnings(session)
    await session.commit()
    rows = await session.execute(
        text(
            "SELECT booking_id,currency,earned_minor,refunded_minor,"
            "GREATEST(earned_minor-refunded_minor,0) AS available_minor,available_at,state "
            "FROM supplier_earnings WHERE supplier_user_id=:user_id "
            "ORDER BY created_at DESC,booking_id"
        ),
        {"user_id": current_user.id},
    )
    return [EarningsResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@admin_router.post(
    "/settlements/run",
    response_model=SettlementRunResponse,
    status_code=201,
    operation_id="createCommercialSettlementRun",
)
async def run_settlement(
    session: SessionDep,
    current_user: CurrentUserDep,
    payout_provider: PayoutProviderDep,
) -> SettlementRunResponse:
    _require_admin(current_user)
    run_id, payout_count, item_count = await create_settlement_run(
        session,
        admin_user_id=current_user.id,
        payout_provider=payout_provider,
    )
    await session.commit()
    return SettlementRunResponse(id=run_id, payout_count=payout_count, item_count=item_count)


@admin_router.get(
    "/payouts",
    response_model=list[PayoutResponse],
    operation_id="listCommercialPayouts",
)
async def list_payouts(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[PayoutResponse]:
    _require_admin(current_user)
    rows = await session.execute(text("SELECT * FROM payouts ORDER BY created_at DESC,id"))
    return [PayoutResponse.model_validate(dict(row)) for row in rows.mappings().all()]


@admin_router.post(
    "/payouts/{payout_id}/confirm",
    response_model=PayoutResponse,
    operation_id="confirmCommercialPayout",
)
async def confirm_payout(
    payout_id: UUID,
    payload: PayoutConfirm,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PayoutResponse:
    _require_admin(current_user)
    await confirm_manual_payout(
        session,
        payout_id=payout_id,
        admin_user_id=current_user.id,
        external_reference=payload.external_reference,
    )
    await session.commit()
    row = await session.execute(text("SELECT * FROM payouts WHERE id=:id"), {"id": payout_id})
    return PayoutResponse.model_validate(dict(row.mappings().one()))


@admin_router.post(
    "/disputes",
    status_code=201,
    operation_id="createCommercialDispute",
)
async def create_dispute(
    payload: DisputeCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, str]:
    _require_admin(current_user)
    dispute_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO payment_disputes "
            "(id,booking_id,payment_transaction_id,provider_dispute_id,"
            "amount_minor,currency,state) VALUES "
            "(:id,:booking_id,:payment_transaction_id,:provider_dispute_id,"
            ":amount,:currency,:state)"
        ),
        {
            "id": dispute_id,
            "booking_id": payload.booking_id,
            "payment_transaction_id": payload.payment_transaction_id,
            "provider_dispute_id": payload.provider_dispute_id,
            "amount": payload.amount_minor,
            "currency": payload.currency,
            "state": payload.state,
        },
    )
    await session.commit()
    return {"id": str(dispute_id), "state": payload.state}


@admin_router.post(
    "/invoices",
    status_code=201,
    operation_id="issueCommercialInvoice",
)
async def issue_invoice(
    payload: InvoiceCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, object]:
    _require_admin(current_user)
    result = await session.execute(
        text(
            "SELECT booking_id,policy_revision_id,currency,base_amount_minor,tax_minor,"
            "gross_collected_minor FROM booking_commercial_snapshots WHERE booking_id=:booking_id"
        ),
        {"booking_id": payload.booking_id},
    )
    snapshot = result.mappings().one_or_none()
    if snapshot is None:
        raise ApiError(
            status_code=409,
            code="COMMERCIAL_SNAPSHOT_REQUIRED",
            message="Booking commercial snapshot is required before issuing a document.",
        )
    document_id = uuid4()
    total = int(snapshot["gross_collected_minor"])
    if payload.document_type == "credit_note":
        total = 0
    await session.execute(
        text(
            "INSERT INTO invoice_records "
            "(id,booking_id,document_type,document_number,currency,taxable_amount_minor,tax_minor,"
            "total_minor,policy_revision_id,related_document_id,issued_by_user_id) VALUES "
            "(:id,:booking_id,:document_type,:document_number,:currency,:taxable,:tax,:total,"
            ":policy_revision_id,:related_document_id,:user_id)"
        ),
        {
            "id": document_id,
            "booking_id": payload.booking_id,
            "document_type": payload.document_type,
            "document_number": payload.document_number,
            "currency": snapshot["currency"],
            "taxable": int(snapshot["base_amount_minor"]),
            "tax": int(snapshot["tax_minor"]) if payload.document_type == "invoice" else 0,
            "total": total,
            "policy_revision_id": snapshot["policy_revision_id"],
            "related_document_id": payload.related_document_id,
            "user_id": current_user.id,
        },
    )
    await session.commit()
    return {
        "id": document_id,
        "document_number": payload.document_number,
        "document_type": payload.document_type,
    }


@admin_router.get("/metrics", operation_id="getCommercialMetrics")
async def commercial_metrics(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, int | float | None]:
    _require_admin(current_user)
    row = (
        (
            await session.execute(
                text(
                    "SELECT COALESCE(SUM(gross_collected_minor),0) AS gmv_minor,"
                    "COALESCE(SUM(platform_net_minor),0) AS platform_revenue_minor,"
                    "COALESCE(SUM(supplier_net_minor),0) AS supplier_earnings_minor,"
                    "COALESCE(SUM(tax_minor),0) AS tax_liability_minor,COUNT(*) AS booking_count "
                    "FROM booking_commercial_snapshots"
                )
            )
        )
        .mappings()
        .one()
    )
    gmv = int(row["gmv_minor"])
    platform = int(row["platform_revenue_minor"])
    return {
        "gmv_minor": gmv,
        "platform_revenue_minor": platform,
        "supplier_earnings_minor": int(row["supplier_earnings_minor"]),
        "tax_liability_minor": int(row["tax_liability_minor"]),
        "booking_count": int(row["booking_count"]),
        "take_rate": (platform / gmv) if gmv else None,
    }
