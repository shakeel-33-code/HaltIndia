from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class MembershipPlanState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class MembershipPlanCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    price_minor: int = Field(ge=0, le=100_000_000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    period_days: int = Field(ge=1, le=730)
    entitlements: dict[str, object] = Field(default_factory=dict)


class MembershipPlanStateUpdate(BaseModel):
    state: MembershipPlanState


class MembershipPlanResponse(BaseModel):
    id: UUID
    code: str
    name: str
    description: str | None
    price_minor: int
    currency: str
    period_days: int
    entitlements: dict[str, object]
    state: MembershipPlanState
    created_at: datetime


class MembershipCheckoutResponse(BaseModel):
    id: UUID
    subscription_id: UUID
    provider: str
    provider_order_id: str
    amount_minor: int
    currency: str
    status: str
    checkout_key_id: str


class MembershipCheckoutVerification(BaseModel):
    provider_payment_id: str = Field(min_length=3, max_length=160)
    provider_signature: str = Field(min_length=16, max_length=256)


class MembershipSubscriptionResponse(BaseModel):
    id: UUID
    plan_id: UUID
    plan_code: str
    plan_name: str
    state: str
    starts_at: datetime | None
    current_period_end: datetime | None
    cancelled_at: datetime | None
    entitlements: dict[str, object]


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class CollectionItemCreate(BaseModel):
    resource_type: str = Field(pattern=r"^(trip|parking|stay|route_service|program|community)$")
    resource_id: UUID
    note: str | None = Field(default=None, max_length=500)


class CollectionItemResponse(BaseModel):
    id: UUID
    resource_type: str
    resource_id: UUID
    note: str | None
    created_at: datetime


class CollectionResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    items: list[CollectionItemResponse]
    created_at: datetime
    updated_at: datetime


class JournalEntryCreate(BaseModel):
    trip_id: UUID | None = None
    title: str = Field(min_length=1, max_length=160)
    body: str | None = Field(default=None, max_length=10000)
    visited_at: datetime | None = None
    expense_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class JournalEntryResponse(BaseModel):
    id: UUID
    trip_id: UUID | None
    title: str
    body: str | None
    visited_at: datetime | None
    expense_minor: int | None
    currency: str | None
    created_at: datetime


class RetentionSummary(BaseModel):
    active_membership: bool
    saved_collections: int
    saved_items: int
    active_trips: int
    journal_entries: int
    reviews_written: int
    community_memberships: int
