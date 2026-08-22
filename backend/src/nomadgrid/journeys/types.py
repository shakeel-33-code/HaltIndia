from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class JourneyPoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    label: str | None = Field(default=None, max_length=160)


class TripCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    origin: JourneyPoint
    destination: JourneyPoint
    waypoints: list[JourneyPoint] = Field(default_factory=list, max_length=50)
    vehicle_id: UUID | None = None

    @model_validator(mode="after")
    def endpoints_differ(self) -> TripCreate:
        if (
            self.origin.latitude == self.destination.latitude
            and self.origin.longitude == self.destination.longitude
            and not self.waypoints
        ):
            raise ValueError("origin and destination must differ")
        return self


class TripResponse(BaseModel):
    id: UUID
    name: str
    vehicle_id: UUID | None
    state: str
    origin: JourneyPoint
    destination: JourneyPoint
    waypoints: list[JourneyPoint]
    route_distance_m: int
    route_duration_s: int
    routing_provider: str
    routing_provider_version: str
    route_revision: int
    calculated_at: datetime
    route_expires_at: datetime


class JourneyResourceType(StrEnum):
    PARKING = "parking"
    STAY = "stay"
    ROUTE_SERVICE = "route_service"
    SAFETY_ALERT = "safety_alert"
    PROGRAM = "program"


class CorridorItem(BaseModel):
    resource_type: JourneyResourceType
    resource_id: UUID
    title: str
    latitude: float
    longitude: float
    route_distance_m: float
    category: str | None = None
    confidence: str | None = None
    freshness: str | None = None
    compatibility: str | None = None
    explanation: list[str]


class CorridorSearchResponse(BaseModel):
    trip_id: UUID
    route_revision: int
    max_detour_m: int
    items: list[CorridorItem]


class RouteCorrectionCreate(BaseModel):
    trip_id: UUID | None = None
    category: str = Field(
        pattern=(
            r"^(road_closed|private_road|low_clearance|narrow_access|poor_surface|"
            r"seasonal_access|vehicle_restriction|wrong_location|other)$"
        )
    )
    location: JourneyPoint
    note: str = Field(min_length=5, max_length=2000)
    max_height_cm: int | None = Field(default=None, gt=0, le=1000)
    max_width_cm: int | None = Field(default=None, gt=0, le=1000)
    max_weight_kg: int | None = Field(default=None, gt=0, le=200_000)


class RouteCorrectionResponse(BaseModel):
    id: UUID
    trip_id: UUID | None
    category: str
    location: JourneyPoint
    note: str
    moderation_state: str
    max_height_cm: int | None
    max_width_cm: int | None
    max_weight_kg: int | None
    created_at: datetime


class RouteCorrectionDecision(BaseModel):
    state: str = Field(pattern=r"^(approved|rejected|resolved)$")
    resolution_note: str | None = Field(default=None, max_length=2000)


class OfflinePackResponse(BaseModel):
    id: UUID
    trip_id: UUID
    route_revision: int
    snapshot: dict[str, object]
    generated_at: datetime
    expires_at: datetime
