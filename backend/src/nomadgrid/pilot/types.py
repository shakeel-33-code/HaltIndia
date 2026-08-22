from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class PilotEventType(StrEnum):
    LANDING_VIEW = "landing_view"
    ONBOARDING_STARTED = "onboarding_started"
    ONBOARDING_COMPLETED = "onboarding_completed"
    VEHICLE_COMPLETED = "vehicle_completed"
    TRIP_CREATED = "trip_created"
    CORRIDOR_SEARCH_COMPLETED = "corridor_search_completed"
    BOOKING_STARTED = "booking_started"
    BOOKING_CONFIRMED = "booking_confirmed"
    BOOKING_CANCELLED = "booking_cancelled"
    SUPPORT_OPENED = "support_opened"
    REVIEW_SUBMITTED = "review_submitted"


class PilotOutcome(StrEnum):
    SUCCESS = "success"
    RESULTS = "results"
    ZERO_RESULTS = "zero_results"
    ERROR = "error"
    ABANDONED = "abandoned"


class PilotCaseType(StrEnum):
    SEARCH_GAP = "search_gap"
    SUPPLY = "supply"
    BOOKING = "booking"
    PAYMENT = "payment"
    SUPPORT = "support"
    TRUST = "trust"
    SAFETY = "safety"
    ROUTING = "routing"
    DATA_FRESHNESS = "data_freshness"
    OTHER = "other"


class PilotCaseSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PilotCaseState(StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class PilotBounds(BaseModel):
    min_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_latitude: float = Field(ge=-90, le=90)
    max_longitude: float = Field(ge=-180, le=180)


class PilotConfigResponse(BaseModel):
    enabled: bool
    configured: bool
    corridor_code: str | None
    corridor_name: str | None
    bounds: PilotBounds | None
    support_mode: str
    stage: str


class PilotEventCreate(BaseModel):
    anonymous_session_id: UUID
    event_type: PilotEventType
    screen: str | None = Field(default=None, min_length=1, max_length=80)
    resource_type: str | None = Field(default=None, min_length=1, max_length=40)
    resource_id: UUID | None = None
    outcome: PilotOutcome | None = None
    latency_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class PilotEventResponse(BaseModel):
    id: UUID
    accepted_at: datetime


class PilotCaseCreate(BaseModel):
    case_type: PilotCaseType
    severity: PilotCaseSeverity
    summary: str = Field(min_length=5, max_length=1000)
    resource_type: str | None = Field(default=None, min_length=1, max_length=40)
    resource_id: UUID | None = None


class PilotCaseUpdate(BaseModel):
    state: PilotCaseState
    resolution_note: str | None = Field(default=None, max_length=2000)


class PilotCaseResponse(BaseModel):
    id: UUID
    case_type: PilotCaseType
    severity: PilotCaseSeverity
    state: PilotCaseState
    summary: str
    resource_type: str | None
    resource_id: UUID | None
    resolution_note: str | None
    opened_by_user_id: UUID
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class PilotMetricBucket(BaseModel):
    key: str
    count: int


class PilotMetricsResponse(BaseModel):
    window_days: int
    unique_sessions: int
    total_events: int
    event_counts: list[PilotMetricBucket]
    corridor_searches: int
    corridor_zero_results: int
    search_success_rate: float | None
    open_cases: int
    critical_open_cases: int
