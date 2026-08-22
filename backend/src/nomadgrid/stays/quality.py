from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StayQualityTier(StrEnum):
    ESSENTIAL = "essential"
    COMFORT = "comfort"
    MANAGED = "managed"
    REMOTE_HOST = "remote_host"


@dataclass(frozen=True)
class QualityFacts:
    secure_access: bool
    sleeping_area_clean: bool
    sanitation_usable: bool
    room_privacy: str
    bathroom_privacy: str
    climate_comfort: str
    local_support_available: bool
    limitations: str | None
    business_verification_state: str
    arrival_instructions: str | None


def quality_failures(tier: StayQualityTier, facts: QualityFacts) -> list[str]:
    failures: list[str] = []
    if not facts.secure_access:
        failures.append("secure_access_required")
    if not facts.sleeping_area_clean:
        failures.append("clean_sleeping_area_required")
    if not facts.sanitation_usable:
        failures.append("usable_sanitation_required")
    if facts.bathroom_privacy == "none":
        failures.append("bathroom_access_required")

    if tier is StayQualityTier.COMFORT:
        if facts.room_privacy not in {"private", "entire_place"}:
            failures.append("comfort_private_space_required")
        if facts.climate_comfort == "not_disclosed":
            failures.append("comfort_climate_disclosure_required")
    elif tier is StayQualityTier.MANAGED:
        if facts.business_verification_state != "verified":
            failures.append("managed_business_verification_required")
    elif tier is StayQualityTier.REMOTE_HOST:
        if not facts.local_support_available:
            failures.append("remote_local_support_required")
        if not facts.limitations or not facts.limitations.strip():
            failures.append("remote_limitations_required")
        if not facts.arrival_instructions or not facts.arrival_instructions.strip():
            failures.append("remote_arrival_directions_required")
    return failures
