"""Calendar-date helpers. Rules use calendar days (India time), so we use plain `date`, never datetime."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")


def today_in_india() -> date:
    return datetime.now(INDIA).date()


def day_of_following_month(d: date, day: int) -> date:
    """The given day of the month after `d`'s month, e.g. (2026-12-19, 10) -> 2027-01-10."""
    if not 1 <= day <= 28:  # 28 keeps every month valid; no current rule needs more
        raise ValueError(f"Day must be 1-28: {day}")
    if d.month == 12:
        return date(d.year + 1, 1, day)
    return date(d.year, d.month + 1, day)
