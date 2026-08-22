from __future__ import annotations

from datetime import UTC, datetime, timedelta

from nomadgrid.route_services.service import (
    confidence_for_verification,
    freshness_deadline,
    freshness_state,
)
from nomadgrid.route_services.types import (
    ConfidenceLevel,
    RouteServiceCategory,
    SourceType,
    VerificationMethod,
)


def test_category_freshness_windows_are_deterministic() -> None:
    verified = datetime(2026, 1, 1, tzinfo=UTC)
    assert freshness_deadline(
        RouteServiceCategory.WATER, verified_at=verified
    ) == verified + timedelta(days=14)
    assert freshness_deadline(
        RouteServiceCategory.SANITATION, verified_at=verified
    ) == verified + timedelta(days=14)
    assert freshness_deadline(
        RouteServiceCategory.MECHANIC, verified_at=verified
    ) == verified + timedelta(days=30)
    assert freshness_deadline(
        RouteServiceCategory.FUEL, verified_at=verified
    ) == verified + timedelta(days=7)
    assert freshness_deadline(
        RouteServiceCategory.EMERGENCY, verified_at=verified
    ) == verified + timedelta(days=7)


def test_freshness_never_hides_expired_state() -> None:
    now = datetime(2026, 1, 20, tzinfo=UTC)
    assert freshness_state(expires_at=None, now=now) == "unverified"
    assert freshness_state(expires_at=now + timedelta(seconds=1), now=now) == "fresh"
    assert freshness_state(expires_at=now, now=now) == "stale"
    assert freshness_state(expires_at=now - timedelta(seconds=1), now=now) == "stale"


def test_confidence_policy_is_explainable() -> None:
    confidence, reason = confidence_for_verification(
        source_type=SourceType.GOVERNMENT,
        verification_method=VerificationMethod.GOVERNMENT_SOURCE,
    )
    assert confidence is ConfidenceLevel.HIGH
    assert reason == "authoritative_recent_verification"

    confidence, reason = confidence_for_verification(
        source_type=SourceType.COMMUNITY,
        verification_method=VerificationMethod.COMMUNITY_CONFIRMED,
    )
    assert confidence is ConfidenceLevel.MEDIUM
    assert reason == "moderated_community_confirmation"
