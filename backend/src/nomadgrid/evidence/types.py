from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class PilotParticipantState(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    COMPLETED = "completed"
    WITHDRAWN = "withdrawn"


class LaunchDecision(StrEnum):
    CONTINUE = "continue"
    PAUSE = "pause"
    EXPAND = "expand"
    STOP = "stop"


class PilotParticipantCreate(BaseModel):
    user_id: UUID
    cohort_label: str = Field(min_length=2, max_length=80)
    terms_version: str = Field(min_length=1, max_length=40)


class PilotParticipantUpdate(BaseModel):
    state: PilotParticipantState


class PilotParticipantResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    user_id: UUID
    state: PilotParticipantState
    cohort_label: str
    terms_version: str
    invited_by_user_id: UUID
    accepted_at: datetime | None
    completed_at: datetime | None
    withdrawn_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EvidenceSnapshotResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    window_days: int
    published_parking: int
    published_stays: int
    corridor_searches: int
    corridor_zero_results: int
    search_success_rate: float | None
    confirmed_bookings: int
    cancelled_bookings: int
    cancellation_rate: float | None
    critical_open_cases: int
    invited_participants: int
    active_participants: int
    completed_participants: int
    withdrawn_participants: int
    min_published_supply: int
    min_stage_gate_searches: int
    min_search_success_rate: float
    min_confirmed_bookings: int
    max_critical_open_cases: int
    min_active_participants: int
    min_completed_participants: int
    max_cancellation_rate: float
    expansion_ready: bool
    blockers: list[str]
    evidence_sha256: str
    created_by_user_id: UUID
    created_at: datetime


class LaunchDecisionCreate(BaseModel):
    evidence_snapshot_id: UUID
    economic_snapshot_id: UUID | None = None
    decision: LaunchDecision
    rationale: str = Field(min_length=10, max_length=2000)


class LaunchDecisionResponse(BaseModel):
    id: UUID
    corridor_id: UUID
    evidence_snapshot_id: UUID
    economic_snapshot_id: UUID | None
    decision: LaunchDecision
    rationale: str
    decided_by_user_id: UUID
    created_at: datetime
