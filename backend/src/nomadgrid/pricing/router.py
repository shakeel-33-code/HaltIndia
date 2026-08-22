from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.pricing.service import BillingUnit
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/listings", tags=["pricing"])


class PricingStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class ListingPricingUpdate(BaseModel):
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    billing_unit: BillingUnit
    unit_price_minor: int = Field(ge=1, le=100_000_000)
    minimum_units: int = Field(default=1, ge=1, le=365)
    status: PricingStatus = PricingStatus.ACTIVE


class ListingPricingResponse(BaseModel):
    listing_id: UUID
    currency: str
    billing_unit: BillingUnit
    unit_price_minor: int
    minimum_units: int
    status: PricingStatus


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


async def _require_owned_listing(session: SessionDep, user_id: UUID, listing_id: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT 1 FROM parking_listings l JOIN properties p ON p.id=l.property_id "
            "WHERE l.id=:listing_id AND p.owner_user_id=:user_id AND l.state <> 'archived'"
        ),
        {"listing_id": listing_id, "user_id": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="LISTING_NOT_FOUND", message="Listing not found.")


async def _load_pricing(session: SessionDep, listing_id: UUID) -> ListingPricingResponse:
    result = await session.execute(
        text(
            "SELECT listing_id, currency, billing_unit, unit_price_minor, minimum_units, status "
            "FROM parking_listing_pricing WHERE listing_id=:listing_id"
        ),
        {"listing_id": listing_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="PRICING_NOT_FOUND", message="Pricing not found.")
    return ListingPricingResponse.model_validate(dict(row))


@router.get(
    "/{listing_id}/pricing",
    response_model=ListingPricingResponse,
    operation_id="getMyListingPricing",
)
async def get_listing_pricing(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ListingPricingResponse:
    _require_host(current_user)
    await _require_owned_listing(session, current_user.id, listing_id)
    return await _load_pricing(session, listing_id)


@router.put(
    "/{listing_id}/pricing",
    response_model=ListingPricingResponse,
    operation_id="putMyListingPricing",
)
async def put_listing_pricing(
    listing_id: UUID,
    payload: ListingPricingUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ListingPricingResponse:
    _require_host(current_user)
    await _require_owned_listing(session, current_user.id, listing_id)
    await session.execute(
        text(
            "INSERT INTO parking_listing_pricing "
            "(listing_id, currency, billing_unit, unit_price_minor, minimum_units, status) "
            "VALUES (:listing_id, :currency, :billing_unit, :unit_price_minor, "
            ":minimum_units, :status) ON CONFLICT (listing_id) DO UPDATE SET "
            "currency=EXCLUDED.currency, billing_unit=EXCLUDED.billing_unit, "
            "unit_price_minor=EXCLUDED.unit_price_minor, minimum_units=EXCLUDED.minimum_units, "
            "status=EXCLUDED.status, updated_at=now()"
        ),
        {"listing_id": listing_id, **payload.model_dump()},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="listing.pricing_updated",
        target_type="parking_listing",
        target_id=listing_id,
        metadata={"billing_unit": payload.billing_unit.value, "currency": payload.currency},
    )
    await session.commit()
    return await _load_pricing(session, listing_id)
