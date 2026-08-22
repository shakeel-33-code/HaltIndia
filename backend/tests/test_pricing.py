from __future__ import annotations

from datetime import UTC, datetime, timedelta

from nomadgrid.pricing.service import BillingUnit, calculate_billable_units


def test_flat_pricing_and_minimum_units() -> None:
    starts_at = datetime(2026, 8, 22, 12, tzinfo=UTC)
    ends_at = starts_at + timedelta(hours=3)
    assert (
        calculate_billable_units(
            starts_at=starts_at,
            ends_at=ends_at,
            billing_unit=BillingUnit.FLAT,
            minimum_units=1,
        )
        == 1
    )
    assert (
        calculate_billable_units(
            starts_at=starts_at,
            ends_at=ends_at,
            billing_unit=BillingUnit.FLAT,
            minimum_units=2,
        )
        == 2
    )


def test_hour_and_day_pricing_round_up_partial_units() -> None:
    starts_at = datetime(2026, 8, 22, 12, tzinfo=UTC)
    assert (
        calculate_billable_units(
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=1, seconds=1),
            billing_unit=BillingUnit.HOUR,
            minimum_units=1,
        )
        == 2
    )
    assert (
        calculate_billable_units(
            starts_at=starts_at,
            ends_at=starts_at + timedelta(days=1, seconds=1),
            billing_unit=BillingUnit.DAY,
            minimum_units=1,
        )
        == 2
    )
