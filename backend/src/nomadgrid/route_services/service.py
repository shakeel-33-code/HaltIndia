from __future__ import annotations

from datetime import UTC, datetime, timedelta

from nomadgrid.route_services.types import (
    ConfidenceLevel,
    RouteServiceCategory,
    SourceType,
    VerificationMethod,
)

_FRESHNESS_DAYS: dict[RouteServiceCategory, int] = {
    RouteServiceCategory.WATER: 14,
    RouteServiceCategory.SANITATION: 14,
    RouteServiceCategory.MECHANIC: 30,
    RouteServiceCategory.FUEL: 7,
    RouteServiceCategory.EMERGENCY: 7,
}


def freshness_deadline(
    category: RouteServiceCategory, *, verified_at: datetime | None = None
) -> datetime:
    base = verified_at or datetime.now(UTC)
    return base + timedelta(days=_FRESHNESS_DAYS[category])


def freshness_state(*, expires_at: datetime | None, now: datetime | None = None) -> str:
    if expires_at is None:
        return "unverified"
    current = now or datetime.now(UTC)
    return "fresh" if expires_at > current else "stale"


def confidence_for_verification(
    *, source_type: SourceType, verification_method: VerificationMethod
) -> tuple[ConfidenceLevel, str]:
    if source_type in {SourceType.NOMADGRID_STAFF, SourceType.GOVERNMENT}:
        return ConfidenceLevel.HIGH, "authoritative_recent_verification"
    if source_type is SourceType.PARTNER and verification_method is VerificationMethod.PARTNER_FEED:
        return ConfidenceLevel.HIGH, "reviewed_partner_verification"
    if source_type is SourceType.BUSINESS:
        return ConfidenceLevel.MEDIUM, "business_recent_confirmation"
    return ConfidenceLevel.MEDIUM, "moderated_community_confirmation"
