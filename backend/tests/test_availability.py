from __future__ import annotations

from datetime import datetime, time, timezone

from nomadgrid.inventory.availability import AvailabilityException, WeeklyRule, is_available


def test_weekly_rule_covers_overnight_period() -> None:
    start = datetime(2026, 8, 24, 15, 0, tzinfo=timezone.utc)
    end = datetime(2026, 8, 24, 20, 0, tzinfo=timezone.utc)
    rules = [WeeklyRule(weekday=0, start_local=time(18, 0), end_local=time(8, 0))]
    assert is_available(start, end, "Asia/Kolkata", rules, []) is True


def test_unavailable_exception_blocks_rule() -> None:
    start = datetime(2026, 8, 24, 15, 0, tzinfo=timezone.utc)
    end = datetime(2026, 8, 24, 20, 0, tzinfo=timezone.utc)
    rules = [WeeklyRule(weekday=0, start_local=time(18, 0), end_local=time(8, 0))]
    exceptions = [
        AvailabilityException(
            starts_at=datetime(2026, 8, 24, 16, 0, tzinfo=timezone.utc),
            ends_at=datetime(2026, 8, 24, 17, 0, tzinfo=timezone.utc),
            is_available=False,
        )
    ]
    assert is_available(start, end, "Asia/Kolkata", rules, exceptions) is False


def test_explicit_available_exception_can_open_closed_time() -> None:
    start = datetime(2026, 8, 25, 10, 0, tzinfo=timezone.utc)
    end = datetime(2026, 8, 25, 11, 0, tzinfo=timezone.utc)
    exceptions = [
        AvailabilityException(
            starts_at=start,
            ends_at=end,
            is_available=True,
        )
    ]
    assert is_available(start, end, "UTC", [], exceptions) is True
