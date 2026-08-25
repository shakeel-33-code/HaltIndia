from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.professional.router import _organization_access

router = APIRouter(
    prefix="/v1/me/professional",
    tags=["professional-host-finance"],
)


class ReconciliationIssue(BaseModel):
    booking_id: UUID
    issue_code: str
    detail: str


class ReconciliationResponse(BaseModel):
    organization_id: UUID
    ok: bool
    issues: list[ReconciliationIssue]


@router.get(
    "/organizations/{organization_id}/reconciliation",
    response_model=ReconciliationResponse,
    operation_id="reconcileMyHostOrganization",
)
async def reconcile_organization(
    organization_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ReconciliationResponse:
    """Surface cross-domain financial invariants without changing financial truth."""

    await _organization_access(
        session,
        organization_id,
        current_user.id,
        "finance",
    )
    result = await session.execute(
        text(
            "WITH org_bookings AS ("
            " SELECT b.id,b.status FROM bookings b"
            " JOIN inventory_allocations a ON a.id=b.allocation_id"
            " JOIN inventory_units i ON i.id=a.inventory_unit_id"
            " JOIN bookable_resources br ON br.id=i.resource_id"
            " JOIN host_organization_properties hp ON hp.property_id=br.property_id"
            " WHERE hp.organization_id=:org AND b.status IN ('confirmed','cancelled')"
            ") "
            "SELECT ob.id AS booking_id,"
            " CASE"
            "  WHEN bcs.booking_id IS NULL THEN 'commercial_snapshot_missing'"
            "  WHEN po.status='paid' AND se.booking_id IS NULL THEN 'supplier_earning_missing'"
            "  WHEN se.booking_id IS NOT NULL AND se.earned_minor<>bcs.supplier_net_minor"
            "    THEN 'supplier_earning_mismatch'"
            "  WHEN se.refunded_minor>se.earned_minor THEN 'supplier_refund_exceeds_earning'"
            "  ELSE NULL"
            " END AS issue_code "
            "FROM org_bookings ob"
            " LEFT JOIN booking_commercial_snapshots bcs ON bcs.booking_id=ob.id"
            " LEFT JOIN payment_orders po ON po.booking_id=ob.id"
            " LEFT JOIN supplier_earnings se ON se.booking_id=ob.id"
            " WHERE bcs.booking_id IS NULL"
            " OR (po.status='paid' AND se.booking_id IS NULL)"
            " OR (se.booking_id IS NOT NULL AND se.earned_minor<>bcs.supplier_net_minor)"
            " OR (se.booking_id IS NOT NULL AND se.refunded_minor>se.earned_minor)"
            " ORDER BY ob.id"
        ),
        {"org": organization_id},
    )
    details = {
        "commercial_snapshot_missing": (
            "Confirmed/cancelled booking has no immutable commercial snapshot."
        ),
        "supplier_earning_missing": (
            "Paid booking has no supplier earning projection."
        ),
        "supplier_earning_mismatch": (
            "Supplier earning does not match the booking commercial supplier net."
        ),
        "supplier_refund_exceeds_earning": (
            "Refunded supplier amount exceeds the recorded earning."
        ),
    }
    issues = [
        ReconciliationIssue(
            booking_id=row["booking_id"],
            issue_code=str(row["issue_code"]),
            detail=details[str(row["issue_code"])],
        )
        for row in result.mappings().all()
    ]
    return ReconciliationResponse(
        organization_id=organization_id,
        ok=not issues,
        issues=issues,
    )
