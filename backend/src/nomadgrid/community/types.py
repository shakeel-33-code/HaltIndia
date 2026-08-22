from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CommunityScopeType(StrEnum):
    ROUTE = "route"
    DESTINATION = "destination"
    INTEREST = "interest"
    TRIP = "trip"


class CommunityVisibility(StrEnum):
    PUBLIC = "public"
    PRIVATE = "private"


class CommunityThreadKind(StrEnum):
    LOCAL_VERIFICATION = "local_verification"
    ROUTE_ALERT = "route_alert"
    DESTINATION_ADVICE = "destination_advice"
    MEETUP = "meetup"
    SAFETY_DISCUSSION = "safety_discussion"


class SafetyAlertCategory(StrEnum):
    ROAD_CLOSED = "road_closed"
    HAZARD = "hazard"
    WEATHER_DISRUPTION = "weather_disruption"
    FUEL_UNAVAILABLE = "fuel_unavailable"
    UNSAFE_AREA_REPORT = "unsafe_area_report"
    VEHICLE_ACCESS_PROBLEM = "vehicle_access_problem"
    FACILITY_CLOSED = "facility_closed"
    MEDICAL_EMERGENCY_INFO = "medical_emergency_info"
    REGULATORY_DISRUPTION = "regulatory_disruption"
    OTHER = "other"


class SafetyAlertSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CommunityCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=2000)
    scope_type: CommunityScopeType
    visibility: CommunityVisibility = CommunityVisibility.PUBLIC
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, ge=0.1, le=250)

    @field_validator("radius_km")
    @classmethod
    def radius_requires_location(cls, value: float | None, info: object) -> float | None:
        return value


class CommunityResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    description: str | None
    scope_type: CommunityScopeType
    visibility: CommunityVisibility
    latitude: float | None
    longitude: float | None
    radius_km: float | None
    member_count: int
    created_at: datetime


class CommunityThreadCreate(BaseModel):
    kind: CommunityThreadKind
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=1, max_length=5000)


class CommunityThreadResponse(BaseModel):
    id: UUID
    community_id: UUID
    author_user_id: UUID
    author_display_name: str | None
    kind: CommunityThreadKind
    title: str
    body: str
    created_at: datetime


class CommunityMembershipUpdate(BaseModel):
    state: str = Field(pattern=r"^(active|banned)$")
    role: str | None = Field(default=None, pattern=r"^(moderator|member)$")


class DirectConversationResponse(BaseModel):
    id: UUID
    other_user_id: UUID
    other_display_name: str | None
    unread_count: int
    last_message_at: datetime | None = None


class DirectMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class DirectMessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_user_id: UUID
    body: str
    created_at: datetime


class DirectMessagePage(BaseModel):
    items: list[DirectMessageResponse]
    next_cursor: str | None = None


class SafetyAlertCreate(BaseModel):
    category: SafetyAlertCategory
    severity: SafetyAlertSeverity
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=1, max_length=4000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    route_context: str | None = Field(default=None, max_length=240)
    starts_at: datetime | None = None
    expires_at: datetime


class SafetyAlertResponse(BaseModel):
    id: UUID
    category: SafetyAlertCategory
    severity: SafetyAlertSeverity
    title: str
    description: str
    latitude: float
    longitude: float
    route_context: str | None
    starts_at: datetime
    expires_at: datetime
    moderation_state: str
    confidence_level: str
    created_at: datetime


class SafetyAlertDecision(BaseModel):
    approve: bool
    confidence_level: str = Field(default="medium", pattern=r"^(low|medium|high)$")


class SafetyAlertObservationCreate(BaseModel):
    observation_type: str = Field(pattern=r"^(confirm|dispute|resolved)$")
    note: str | None = Field(default=None, max_length=1000)


class SafetyAlertObservationDecision(BaseModel):
    accept: bool


class CommunityReportCreate(BaseModel):
    target_type: str = Field(pattern=r"^(user|thread|direct_message|safety_alert)$")
    target_id: UUID
    reason: str = Field(pattern=r"^(spam|harassment|unsafe_content|misinformation|privacy|other)$")
    details: str | None = Field(default=None, max_length=2000)


class CommunityReportResponse(BaseModel):
    id: UUID
    reporter_user_id: UUID
    target_type: str
    target_id: UUID
    reason: str
    details: str | None
    state: str
    created_at: datetime


class CommunityReportDecision(BaseModel):
    resolve: bool
