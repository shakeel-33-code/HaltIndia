from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, Field, model_validator


class OperatorVerificationState(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class ProgramCategory(StrEnum):
    TOUR = "tour"
    ADVENTURE = "adventure"
    EXPEDITION = "expedition"
    EXPERIENCE = "experience"
    RETREAT = "retreat"
    OTHER = "other"


class ProgramCommerceMode(StrEnum):
    LEAD = "lead"
    AFFILIATE = "affiliate"
    MARKETPLACE_BOOKING = "marketplace_booking"


class ProgramState(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    PAUSED = "paused"
    ARCHIVED = "archived"


class ProgramBookingStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    CANCELLATION_PENDING = "cancellation_pending"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class OperatorProfileUpsert(BaseModel):
    business_name: str = Field(min_length=2, max_length=160)
    legal_name: str = Field(min_length=2, max_length=200)
    registration_number: str = Field(min_length=2, max_length=120)
    license_reference: str | None = Field(default=None, max_length=160)
    insurance_reference: str | None = Field(default=None, max_length=160)
    insurance_expires_on: date | None = None
    website_url: AnyHttpUrl | None = None


class OperatorProfileResponse(BaseModel):
    user_id: UUID
    business_name: str
    legal_name: str
    registration_number: str
    license_reference: str | None
    insurance_reference: str | None
    insurance_expires_on: date | None
    website_url: str | None
    verification_state: OperatorVerificationState
    verification_revision: int
    approved_revision: int | None
    reviewed_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime


class OperatorReview(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=1000)


class OperatorSuspend(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ProgramCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=140)
    title: str = Field(min_length=3, max_length=180)
    summary: str = Field(min_length=10, max_length=500)
    description: str = Field(min_length=20, max_length=8000)
    category: ProgramCategory
    commerce_mode: ProgramCommerceMode
    primary_latitude: float = Field(ge=-90, le=90)
    primary_longitude: float = Field(ge=-180, le=180)
    route_context: str | None = Field(default=None, max_length=500)
    duration_minutes: int = Field(ge=30, le=43_200)
    minimum_age: int | None = Field(default=None, ge=0, le=100)
    maximum_party_size: int = Field(ge=1, le=500)
    external_booking_url: AnyHttpUrl | None = None
    free_cancellation_hours_before: int = Field(default=48, ge=0, le=8760)
    refund_percent_after_cutoff: int = Field(default=50, ge=0, le=100)

    @model_validator(mode="after")
    def validate_commerce_boundary(self) -> ProgramCreate:
        if self.commerce_mode == ProgramCommerceMode.AFFILIATE:
            if self.external_booking_url is None:
                raise ValueError("affiliate programs require an external booking URL")
        elif self.external_booking_url is not None:
            raise ValueError("external booking URL is only valid for affiliate programs")
        return self


class ProgramUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    summary: str | None = Field(default=None, min_length=10, max_length=500)
    description: str | None = Field(default=None, min_length=20, max_length=8000)
    category: ProgramCategory | None = None
    primary_latitude: float | None = Field(default=None, ge=-90, le=90)
    primary_longitude: float | None = Field(default=None, ge=-180, le=180)
    route_context: str | None = Field(default=None, max_length=500)
    duration_minutes: int | None = Field(default=None, ge=30, le=43_200)
    minimum_age: int | None = Field(default=None, ge=0, le=100)
    maximum_party_size: int | None = Field(default=None, ge=1, le=500)
    external_booking_url: AnyHttpUrl | None = None
    free_cancellation_hours_before: int | None = Field(default=None, ge=0, le=8760)
    refund_percent_after_cutoff: int | None = Field(default=None, ge=0, le=100)


class ProgramResponse(BaseModel):
    id: UUID
    operator_user_id: UUID
    operator_business_name: str
    slug: str
    title: str
    summary: str
    description: str
    category: ProgramCategory
    commerce_mode: ProgramCommerceMode
    payment_control: str
    refund_responsibility: str
    primary_latitude: float
    primary_longitude: float
    route_context: str | None
    duration_minutes: int
    minimum_age: int | None
    maximum_party_size: int
    state: ProgramState
    verification_revision: int
    approved_revision: int | None
    created_at: datetime
    updated_at: datetime


class ProgramReview(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=1000)


class DepartureCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(ge=1, le=10_000)
    unit_price_minor: int | None = Field(default=None, ge=1, le=100_000_000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")

    @model_validator(mode="after")
    def validate_window(self) -> DepartureCreate:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("departure timestamps must include a timezone")
        if self.ends_at <= self.starts_at:
            raise ValueError("departure end must be after start")
        return self


class DepartureResponse(BaseModel):
    id: UUID
    program_id: UUID
    starts_at: datetime
    ends_at: datetime
    capacity: int
    reserved_participants: int
    available_participants: int
    unit_price_minor: int | None
    currency: str | None
    status: str


class LeadCreate(BaseModel):
    departure_id: UUID | None = None
    message: str | None = Field(default=None, max_length=2000)


class LeadResponse(BaseModel):
    id: UUID
    program_id: UUID
    traveller_user_id: UUID
    departure_id: UUID | None
    state: str
    message: str | None
    created_at: datetime
    updated_at: datetime


class LeadStateUpdate(BaseModel):
    state: str = Field(pattern=r"^(new|acknowledged|converted|closed)$")


class ReferralCreate(BaseModel):
    departure_id: UUID | None = None


class ReferralResponse(BaseModel):
    id: UUID
    program_id: UUID
    departure_id: UUID | None
    attribution_token: str
    target_url: str
    created_at: datetime


class ProgramBookingCreate(BaseModel):
    participant_count: int = Field(ge=1, le=500)


class ProgramBookingResponse(BaseModel):
    id: UUID
    program_id: UUID
    departure_id: UUID
    traveller_user_id: UUID
    participant_count: int
    status: ProgramBookingStatus
    currency: str
    unit_price_minor: int
    total_minor: int
    payment_expires_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class ProgramPaymentOrderResponse(BaseModel):
    id: UUID
    program_booking_id: UUID
    provider: str
    provider_order_id: str
    amount_minor: int
    currency: str
    status: str
    checkout_key_id: str


class CheckoutVerification(BaseModel):
    provider_payment_id: str = Field(min_length=3, max_length=120)
    provider_signature: str = Field(min_length=16, max_length=256)


class ProgramCancellationResponse(BaseModel):
    booking_id: UUID
    status: ProgramBookingStatus
    refund_amount_minor: int
    currency: str
    provider_refund_id: str | None


class IncidentCreate(BaseModel):
    booking_id: UUID | None = None
    category: str = Field(
        pattern=(
            r"^(operator_non_performance|safety|cancellation|refund|"
            r"misrepresentation|other)$"
        )
    )
    severity: str = Field(pattern=r"^(low|medium|high|critical)$")
    description: str = Field(min_length=5, max_length=4000)


class IncidentResponse(BaseModel):
    id: UUID
    program_id: UUID
    booking_id: UUID | None
    reporter_user_id: UUID
    category: str
    severity: str
    description: str
    state: str
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


class IncidentResolution(BaseModel):
    state: str = Field(pattern=r"^(in_review|resolved|dismissed)$")
    resolution_note: str | None = Field(default=None, max_length=2000)


class PartnerSummaryResponse(BaseModel):
    program_count: int
    published_program_count: int
    new_lead_count: int
    confirmed_booking_count: int
    gross_booking_value_minor: int
