from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ResourceType(StrEnum):
    PARKING = "parking"
    STAY = "stay"


class CostType(StrEnum):
    PAYMENT_PROCESSING = "payment_processing"
    SUPPORT = "support"
    VERIFICATION = "verification"
    HOST_ACQUISITION = "host_acquisition"
    TRAVELLER_ACQUISITION = "traveller_acquisition"
    REFUND_HANDLING = "refund_handling"
    FRAUD = "fraud"
    CHARGEBACK = "chargeback"
    OTHER = "other"


class CostDirection(StrEnum):
    COST = "cost"
    REVERSAL = "reversal"


class FeeExperimentMethod(StrEnum):
    HOST_INTERVIEW = "host_interview"
    TRAVELLER_INTERVIEW = "traveller_interview"
    CONCIERGE_QUOTE = "concierge_quote"
    SEQUENTIAL_POLICY_TEST = "sequential_policy_test"


class FeeExperimentState(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class FeeAudience(StrEnum):
    HOST = "host"
    TRAVELLER = "traveller"


class FeeResponse(StrEnum):
    ACCEPT = "accept"
    REJECT = "reject"
    NEUTRAL = "neutral"


class CostEventCreate(BaseModel):
    booking_id: UUID | None = None
    resource_type: ResourceType
    cost_type: CostType
    direction: CostDirection = CostDirection.COST
    reverses_event_id: UUID | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    amount_minor: int = Field(default=0, ge=0, le=1_000_000_000)
    support_minutes: int = Field(default=0, ge=0, le=100_000)
    evidence_ref: str = Field(min_length=3, max_length=240)
    note: str | None = Field(default=None, max_length=500)
    occurred_at: datetime

    @model_validator(mode="after")
    def validate_cost_shape(self) -> CostEventCreate:
        if self.amount_minor == 0 and self.support_minutes == 0:
            raise ValueError("Cost event must include an amount or support minutes")
        if self.cost_type is not CostType.SUPPORT and self.support_minutes:
            raise ValueError("support_minutes may only be recorded for support cost events")
        if self.direction is CostDirection.COST and self.reverses_event_id is not None:
            raise ValueError("Normal cost events cannot reverse another event")
        if self.direction is CostDirection.REVERSAL and self.reverses_event_id is None:
            raise ValueError("Reversal events must reference the cost event they reverse")
        return self


class CostEventResponse(CostEventCreate):
    id: UUID
    corridor_id: UUID
    recorded_by_user_id: UUID
    created_at: datetime


class FeeExperimentCreate(BaseModel):
    resource_type: ResourceType
    name: str = Field(min_length=3, max_length=120)
    method: FeeExperimentMethod
    hypothesis: str = Field(min_length=10, max_length=1000)
    target_persona: str = Field(min_length=2, max_length=160)


class FeeExperimentResponse(FeeExperimentCreate):
    id: UUID
    corridor_id: UUID
    state: FeeExperimentState
    created_by_user_id: UUID
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FeeObservationCreate(BaseModel):
    audience: FeeAudience
    response: FeeResponse
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    quoted_order_value_minor: int = Field(ge=1, le=1_000_000_000)
    quoted_traveller_fee_bps: int = Field(ge=0, le=10_000)
    quoted_supplier_fee_bps: int = Field(ge=0, le=10_000)
    evidence_ref: str = Field(min_length=3, max_length=240)
    note: str | None = Field(default=None, max_length=500)
    observed_at: datetime


class FeeObservationResponse(FeeObservationCreate):
    id: UUID
    experiment_id: UUID
    recorded_by_user_id: UUID
    created_at: datetime


class EconomicSnapshotCreate(BaseModel):
    resource_type: ResourceType
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    window_days: int = Field(default=14, ge=1, le=90)
    cost_capture_complete: bool = False
    cost_capture_evidence_ref: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def require_cost_capture_evidence(self) -> EconomicSnapshotCreate:
        if self.cost_capture_complete and not self.cost_capture_evidence_ref:
            raise ValueError("Completed cost capture requires an evidence reference")
        return self


class EconomicSnapshotResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    resource_type: ResourceType
    currency: str
    window_days: int
    booking_count: int
    gross_booking_value_minor: int
    gross_collected_minor: int
    realized_platform_revenue_minor: int
    refunded_booking_count: int
    refunded_minor: int
    refund_rate: float | None
    payment_processing_cost_minor: int
    support_cost_minor: int
    support_minutes: int
    verification_cost_minor: int
    host_acquisition_cost_minor: int
    traveller_acquisition_cost_minor: int
    refund_handling_cost_minor: int
    fraud_cost_minor: int
    chargeback_cost_minor: int
    other_cost_minor: int
    variable_cost_minor: int
    contribution_margin_minor: int
    contribution_margin_per_booking_minor: float | None
    payment_cost_bps: float | None
    support_minutes_per_booking: float | None
    fee_observation_count: int
    fee_acceptance_rate: float | None
    min_economic_bookings: int
    min_contribution_margin_per_booking_minor: int
    max_payment_cost_bps: int
    max_support_minutes_per_booking: float
    max_refund_rate: float
    min_fee_observations: int
    cost_capture_complete: bool
    cost_capture_evidence_ref: str | None
    economics_ready: bool
    blockers: list[str]
    evidence_sha256: str
    created_by_user_id: UUID
    created_at: datetime
