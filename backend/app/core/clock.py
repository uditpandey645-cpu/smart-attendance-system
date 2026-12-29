"""Timezone & mockable clock helpers for Asia/Kolkata."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def get_app_tz(tz_name: str = "Asia/Kolkata"):
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name == "Asia/Kolkata":
            return IST_OFFSET
        return timezone.utc


class Clock:
    """Mockable clock abstraction so timetable & attendance tests are deterministic."""

    def __init__(self, provider: Callable[[], datetime] | None = None, tz_name: str = "Asia/Kolkata") -> None:
        self.tz = get_app_tz(tz_name)
        self._provider = provider

    def now(self) -> datetime:
        dt = self._provider() if self._provider else datetime.now(tz=self.tz)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=self.tz)
        return dt.astimezone(self.tz)

    def set_fixed(self, dt: datetime | None) -> None:
        if dt is None:
            self._provider = None
        else:
            fixed = dt.replace(tzinfo=self.tz) if dt.tzinfo is None else dt.astimezone(self.tz)
            self._provider = lambda: fixed


def parse_time_str(val: str | time) -> time:
    if isinstance(val, time):
        return val
    s = str(val).strip()
    parts = s.split(":")
    hour = int(parts[0])
    minute = int(parts[1])
    second = int(parts[2].split(".")[0]) if len(parts) > 2 else 0
    return time(hour=hour, minute=minute, second=second)


def parse_iso_to_tz(iso_str: str, tz_name: str = "Asia/Kolkata") -> datetime:
    tz = get_app_tz(tz_name)
    cleaned = iso_str.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def format_time_12h(val: str | time) -> str:
    t = parse_time_str(val)
    hour = t.hour % 12 or 12
    suffix = "AM" if t.hour < 12 else "PM"
    return f"{hour:02d}:{t.minute:02d} {suffix}"
