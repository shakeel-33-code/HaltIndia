from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class PolicyResourceType(StrEnum):
    PARKING = "parking"
    STAY = "stay"
    TRAVEL_PROGRAM = "travel_program"


class JurisdictionState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class PolicyPackState(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    RETIRED = "retired"


class ComplianceState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    REVOKED = "revoked"


class ExpansionState(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    MATERIALIZED = "materialized"
    CANCELLED = "cancelled"


class JurisdictionCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,79}$")
    name: str = Field(min_length=2, max_length=160)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    region_code: str | None = Field(default=None, max_length=40)
    min_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_latitude: float = Field(ge=-90, le=90)
    max_longitude: float = Field(ge=-180, le=180)
    legal_owner_user_id: UUID | None = None
    legal_review_ref: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def validate_bounds(self) -> JurisdictionCreate:
        if self.min_latitude >= self.max_latitude or self.min_longitude >= self.max_longitude:
            raise ValueError("Jurisdiction bounds must define a non-empty box")
        return self


class JurisdictionResponse(BaseModel):
    id: UUID
    code: str
    name: str
    country_code: str
    region_code: str | None
    min_latitude: float
    min_longitude: float
    max_latitude: float
    max_longitude: float
    state: JurisdictionState
    legal_owner_user_id: UUID | None
    legal_review_ref: str | None
    created_by_user_id: UUID
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JurisdictionActivate(BaseModel):
    legal_review_ref: str = Field(min_length=3, max_length=240)
    legal_owner_user_id: UUID


class PolicyPackCreate(BaseModel):
    resource_type: PolicyResourceType
    version: int = Field(ge=1, le=100000)
    launch_supported: bool = False
    requires_license: bool = False
    license_kind: str | None = Field(default=None, max_length=80)
    tax_bps: int = Field(default=0, ge=0, le=10000)
    invoice_required: bool = False
    requirements: dict[str, Any] = Field(default_factory=dict)
    effective_at: datetime | None = None

    @model_validator(mode="after")
    def validate_license(self) -> PolicyPackCreate:
        if self.requires_license and not self.license_kind:
            raise ValueError("license_kind is required when requires_license=true")
        return self


class PolicyPackApprove(BaseModel):
    legal_review_ref: str = Field(min_length=3, max_length=240)


class PolicyPackResponse(BaseModel):
    id: UUID
    jurisdiction_id: UUID
    resource_type: PolicyResourceType
    version: int
    state: PolicyPackState
    launch_supported: bool
    requires_license: bool
    license_kind: str | None
    tax_bps: int
    invoice_required: bool
    requirements: dict[str, Any]
    legal_review_ref: str | None
    effective_at: datetime
    created_by_user_id: UUID
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ComplianceEvidenceCreate(BaseModel):
    resource_type: PolicyResourceType
    resource_id: UUID
    evidence_type: str = Field(pattern=r"^(license|permit|registration|tax|insurance|other)$")
    license_kind: str | None = Field(default=None, max_length=80)
    license_reference: str | None = Field(default=None, max_length=160)
    evidence_ref: str = Field(min_length=3, max_length=240)
    issued_on: date | None = None
    expires_on: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> ComplianceEvidenceCreate:
        if self.issued_on and self.expires_on and self.expires_on < self.issued_on:
            raise ValueError("expires_on must not precede issued_on")
        return self


class ComplianceEvidenceReview(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=1000)


class ComplianceEvidenceResponse(BaseModel):
    id: UUID
    jurisdiction_id: UUID
    resource_type: PolicyResourceType
    resource_id: UUID
    evidence_type: str
    license_kind: str | None
    license_reference: str | None
    evidence_ref: str
    issued_on: date | None
    expires_on: date | None
    state: ComplianceState
    submitted_by_user_id: UUID
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime


class PolicyResolutionResponse(BaseModel):
    supported: bool
    jurisdiction_id: UUID | None
    jurisdiction_code: str | None
    policy_pack_id: UUID | None
    policy_version: int | None
    resource_type: PolicyResourceType
    requires_license: bool
    license_kind: str | None
    tax_bps: int
    invoice_required: bool
    requirements: dict[str, Any]
    blockers: list[str]


class ExpansionPlanCreate(BaseModel):
    source_corridor_id: UUID
    target_jurisdiction_id: UUID
    target_code: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,79}$")
    target_version: int = Field(ge=1, le=100000)
    target_name: str = Field(min_length=2, max_length=160)
    acquisition_cohort: str = Field(min_length=2, max_length=160)
    min_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_latitude: float = Field(ge=-90, le=90)
    max_longitude: float = Field(ge=-180, le=180)
    required_resource_types: list[PolicyResourceType] = Field(min_length=1, max_length=3)
    operational_snapshot_id: UUID
    economic_snapshot_id: UUID
    compliance_review_ref: str = Field(min_length=3, max_length=240)

    @model_validator(mode="after")
    def validate_bounds(self) -> ExpansionPlanCreate:
        if self.min_latitude >= self.max_latitude or self.min_longitude >= self.max_longitude:
            raise ValueError("Expansion bounds must define a non-empty box")
        if len(set(self.required_resource_types)) != len(self.required_resource_types):
            raise ValueError("required_resource_types must be unique")
        return self


class ExpansionPlanResponse(BaseModel):
    id: UUID
    source_corridor_id: UUID
    target_jurisdiction_id: UUID
    target_code: str
    target_version: int
    target_name: str
    acquisition_cohort: str
    min_latitude: float
    min_longitude: float
    max_latitude: float
    max_longitude: float
    required_resource_types: list[PolicyResourceType]
    operational_snapshot_id: UUID
    economic_snapshot_id: UUID
    compliance_review_ref: str
    state: ExpansionState
    created_by_user_id: UUID
    approved_by_user_id: UUID | None
    approved_at: datetime | None
    materialized_corridor_id: UUID | None
    created_at: datetime
    updated_at: datetime


class ExpansionReadinessResponse(BaseModel):
    plan_id: UUID
    ready: bool
    blockers: list[str]
