"""Daily and weekly progress against targets."""

from datetime import date, timedelta

from . import clock
from .db import get_conn
from .profiles import MACROS, fetch_targets
from .validation import normalize_phone, parse_date


def _summaries(phone: str, first: date, last: date) -> list[dict] | None:
    phone = normalize_phone(phone)
    start, end = clock.day_bounds(first, last)
    with get_conn() as conn, conn.cursor() as cur:
        targets = fetch_targets(cur, phone)
        if targets is None:
            return None
        cur.execute(
            """
            SELECT (logged_at AT TIME ZONE %s)::date AS day,
                   SUM(calories), SUM(protein), SUM(carbs), SUM(fat)
            FROM meal_logs
            WHERE phone_number = %s AND logged_at >= %s AND logged_at < %s
            GROUP BY day
            """,
            (clock.timezone().key, phone, start, end),
        )
        by_day = {row[0]: row[1:] for row in cur.fetchall()}

    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    return [_build_summary(day, by_day.get(day, (0, 0, 0, 0)), targets) for day in days]


def _build_summary(day: date, totals: tuple, targets: dict) -> dict:
    consumed = {m: float(v or 0) for m, v in zip(MACROS, totals, strict=True)}
    return {
        "date": day.isoformat(),
        "consumed": consumed,
        "targets": targets,
        "percentages": {
            m: round(consumed[m] / targets[m] * 100, 1) if targets[m] > 0 else 0.0 for m in MACROS
        },
    }


def get_daily_summary(phone: str, date_str: str | None = None) -> dict | None:
    """Totals and percentages for one day. None when the user has no profile."""
    day = parse_date(date_str) if date_str else clock.today()
    summaries = _summaries(phone, day, day)
    return summaries[0] if summaries else None


def get_weekly_history(phone: str) -> list[dict] | None:
    """The last 7 days, oldest first. None when the user has no profile."""
    today = clock.today()
    return _summaries(phone, today - timedelta(days=6), today)
