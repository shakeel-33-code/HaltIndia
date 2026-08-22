from datetime import datetime
from zoneinfo import ZoneInfo

from nomadgrid.pricing.service import calculate_stay_nights
from nomadgrid.stays.quality import QualityFacts, StayQualityTier, quality_failures


def _facts(**overrides: object) -> QualityFacts:
    values: dict[str, object] = {
        "secure_access": True,
        "sleeping_area_clean": True,
        "sanitation_usable": True,
        "room_privacy": "private",
        "bathroom_privacy": "private",
        "climate_comfort": "fan",
        "local_support_available": True,
        "limitations": "Narrow final access road.",
        "business_verification_state": "verified",
        "arrival_instructions": "Meet the host at the signed gate.",
    }
    values.update(overrides)
    return QualityFacts(**values)  # type: ignore[arg-type]


def test_quality_tiers_are_explicit_and_explainable() -> None:
    assert quality_failures(StayQualityTier.ESSENTIAL, _facts()) == []
    assert quality_failures(StayQualityTier.COMFORT, _facts()) == []
    assert quality_failures(StayQualityTier.MANAGED, _facts()) == []
    assert quality_failures(StayQualityTier.REMOTE_HOST, _facts()) == []

    assert "secure_access_required" in quality_failures(
        StayQualityTier.ESSENTIAL, _facts(secure_access=False)
    )
    assert "comfort_climate_disclosure_required" in quality_failures(
        StayQualityTier.COMFORT, _facts(climate_comfort="not_disclosed")
    )
    assert "managed_business_verification_required" in quality_failures(
        StayQualityTier.MANAGED, _facts(business_verification_state="pending")
    )
    assert "remote_limitations_required" in quality_failures(
        StayQualityTier.REMOTE_HOST, _facts(limitations="")
    )


def test_stay_nights_use_property_local_calendar_dates() -> None:
    zone = ZoneInfo("Asia/Kolkata")
    starts_at = datetime(2026, 10, 2, 14, 0, tzinfo=zone)
    ends_at = datetime(2026, 10, 5, 10, 0, tzinfo=zone)
    assert (
        calculate_stay_nights(
            starts_at=starts_at,
            ends_at=ends_at,
            timezone_name="Asia/Kolkata",
        )
        == 3
    )


def test_stay_night_calculation_is_not_raw_24_hour_rounding() -> None:
    zone = ZoneInfo("Asia/Kolkata")
    starts_at = datetime(2026, 10, 2, 23, 30, tzinfo=zone)
    ends_at = datetime(2026, 10, 3, 6, 0, tzinfo=zone)
    assert (
        calculate_stay_nights(
            starts_at=starts_at,
            ends_at=ends_at,
            timezone_name="Asia/Kolkata",
        )
        == 1
    )
