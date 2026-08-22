from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class WeeklyRule:
    weekday: int
    start_local: time
    end_local: time


@dataclass(frozen=True)
class AvailabilityException:
    starts_at: datetime
    ends_at: datetime
    is_available: bool


def _window_for(day: date, rule: WeeklyRule, timezone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, rule.start_local, tzinfo=timezone)
    end_day = day if rule.end_local > rule.start_local else day + timedelta(days=1)
    end = datetime.combine(end_day, rule.end_local, tzinfo=timezone)
    return start, end


def _merge_windows(windows: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not windows:
        return []
    ordered = sorted(windows, key=lambda item: item[0])
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for start, end in ordered[1:]:
        previous_start, previous_end = merged[-1]
        if start <= previous_end:
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return merged


def is_available(
    starts_at: datetime,
    ends_at: datetime,
    timezone_name: str,
    rules: list[WeeklyRule],
    exceptions: list[AvailabilityException],
) -> bool:
    """Return whether the full requested instant range is available.

    Weekly rules are interpreted in the property's IANA timezone. Explicit unavailable
    exceptions always block. Explicit available exceptions contribute additional windows.
    """

    timezone = ZoneInfo(timezone_name)
    local_start = starts_at.astimezone(timezone)
    local_end = ends_at.astimezone(timezone)

    unavailable = [
        item
        for item in exceptions
        if not item.is_available and item.starts_at < ends_at and item.ends_at > starts_at
    ]
    if unavailable:
        return False

    first_day = local_start.date() - timedelta(days=1)
    last_day = local_end.date()
    day = first_day
    windows: list[tuple[datetime, datetime]] = []
    while day <= last_day:
        for rule in rules:
            if rule.weekday == day.weekday():
                windows.append(_window_for(day, rule, timezone))
        day += timedelta(days=1)

    for item in exceptions:
        if item.is_available:
            windows.append((item.starts_at.astimezone(timezone), item.ends_at.astimezone(timezone)))

    for start, end in _merge_windows(windows):
        if start <= local_start and end >= local_end:
            return True
    return False
