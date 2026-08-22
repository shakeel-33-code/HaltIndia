from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class RouteServiceCategory(StrEnum):
    WATER = "water"
    SANITATION = "sanitation"
    MECHANIC = "mechanic"
    FUEL = "fuel"
    EMERGENCY = "emergency"


class ModerationState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class OperationalState(StrEnum):
    OPEN = "open"
    TEMPORARILY_CLOSED = "temporarily_closed"
    COULD_NOT_VERIFY = "could_not_verify"
    RETIRED = "retired"


class SeasonalState(StrEnum):
    YEAR_ROUND = "year_round"
    SEASONAL = "seasonal"
    UNKNOWN = "unknown"


class SourceType(StrEnum):
    NOMADGRID_STAFF = "nomadgrid_staff"
    BUSINESS = "business"
    COMMUNITY = "community"
    GOVERNMENT = "government"
    PARTNER = "partner"


class VerificationMethod(StrEnum):
    STAFF_CHECKED = "staff_checked"
    BUSINESS_CONFIRMED = "business_confirmed"
    COMMUNITY_CONFIRMED = "community_confirmed"
    GOVERNMENT_SOURCE = "government_source"
    PARTNER_FEED = "partner_feed"


class ConfidenceLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ObservationType(StrEnum):
    CONFIRM_OPEN = "confirm_open"
    REPORT_CLOSED = "report_closed"
    REPORT_INCORRECT = "report_incorrect"
    COULD_NOT_VERIFY = "could_not_verify"


class WaterDetails(BaseModel):
    potable: bool | None = None
    refill_method: str = Field(pattern=r"^(tap|bottle|tanker|pump|other)$")
    vehicle_accessible: bool = False


class SanitationDetails(BaseModel):
    toilet_available: bool = False
    shower_available: bool = False
    waste_disposal_available: bool = False
    grey_water_disposal: bool = False
    black_water_disposal: bool = False


class RoadServiceDetails(BaseModel):
    twenty_four_hours: bool = False
    roadside_assistance: bool = False
    fuel_types: str | None = Field(default=None, max_length=120)
    emergency_type: str | None = Field(default=None, max_length=80)


class RouteServiceCreate(BaseModel):
    category: RouteServiceCategory
    name: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    city: str = Field(min_length=1, max_length=120)
    region: str = Field(min_length=1, max_length=120)
    country_code: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    seasonal_state: SeasonalState = SeasonalState.UNKNOWN
    source_type: SourceType
    source_reference: str | None = Field(default=None, max_length=512)
    verification_method: VerificationMethod
    water: WaterDetails | None = None
    sanitation: SanitationDetails | None = None
    road: RoadServiceDetails | None = None


class RouteServiceObservationCreate(BaseModel):
    observation_type: ObservationType
    note: str | None = Field(default=None, max_length=1000)


class RouteServiceReviewDecision(BaseModel):
    approve: bool


class RouteServiceObservationDecision(BaseModel):
    accept: bool


class RouteServiceResponse(BaseModel):
    id: UUID
    category: RouteServiceCategory
    name: str
    description: str | None
    city: str
    region: str
    country_code: str
    latitude: float
    longitude: float
    moderation_state: ModerationState
    operational_state: OperationalState
    seasonal_state: SeasonalState
    source_type: SourceType
    verification_method: VerificationMethod
    last_verified_at: datetime | None
    freshness_expires_at: datetime | None
    freshness_state: str
    confidence_level: ConfidenceLevel
    confidence_reason: str
    water: WaterDetails | None = None
    sanitation: SanitationDetails | None = None
    road: RoadServiceDetails | None = None


class RouteServiceSearchItem(RouteServiceResponse):
    distance_m: float


class RouteServiceSearchPage(BaseModel):
    items: list[RouteServiceSearchItem]
    next_cursor: str | None
