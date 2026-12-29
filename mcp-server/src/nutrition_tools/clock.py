"""Calendar-day arithmetic in the users' timezone.

Rows are stored in UTC, but "today" is a local concept: a 22:00 dinner in
São Paulo is already tomorrow in UTC.
"""

import os
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "America/Sao_Paulo"


def timezone() -> ZoneInfo:
    return ZoneInfo(os.environ.get("APP_TIMEZONE") or DEFAULT_TIMEZONE)


def today() -> date:
    return datetime.now(timezone()).date()


def day_bounds(first: date, last: date | None = None) -> tuple[datetime, datetime]:
    """Half-open `[start, end)` instants covering `first` through `last`."""
    tz = timezone()
    end_day = (last or first) + timedelta(days=1)
    return datetime.combine(first, time.min, tz), datetime.combine(end_day, time.min, tz)
