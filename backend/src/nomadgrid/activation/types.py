from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class CorridorState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    RETIRED = "retired"


class ActivationKind(StrEnum):
    IDENTITY = "identity"
    ROUTING = "routing"
    PAYMENTS = "payments"
    STORAGE = "storage"
    ANCHOR_SUPPLY = "anchor_supply"
    OPERATIONS = "operations"


class AttestationState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    FAILED = "failed"


class CorridorCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9-]*$")
    version: int = Field(default=1, ge=1, le=10000)
    name: str = Field(min_length=3, max_length=160)
    acquisition_cohort: str = Field(min_length=2, max_length=120)
    min_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_latitude: float = Field(ge=-90, le=90)
    max_longitude: float = Field(ge=-180, le=180)


class CorridorResponse(BaseModel):
    id: UUID
    code: str
    version: int
    name: str
    acquisition_cohort: str
    state: CorridorState
    min_latitude: float
    min_longitude: float
    max_latitude: float
    max_longitude: float
    created_by_user_id: UUID
    activated_by_user_id: UUID | None
    activated_at: datetime | None
    deactivated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AttestationUpdate(BaseModel):
    state: AttestationState
    evidence_ref: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None


class AttestationResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    kind: ActivationKind
    state: AttestationState
    evidence_ref: str | None
    reviewer_user_id: UUID | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActivationStatusResponse(BaseModel):
    active: bool
    corridor: CorridorResponse | None
    approved_attestations: list[ActivationKind]
    missing_attestations: list[ActivationKind]


class StageGateResponse(BaseModel):
    corridor_id: UUID
    window_days: int
    published_parking: int
    published_stays: int
    corridor_searches: int
    corridor_zero_results: int
    search_success_rate: float | None
    confirmed_bookings: int
    cancelled_bookings: int
    critical_open_cases: int
    expansion_ready: bool
    blockers: list[str]
