from datetime import UTC, date, datetime

from nutrition_tools import clock


def test_day_starts_at_local_midnight(monkeypatch):
    monkeypatch.delenv("APP_TIMEZONE", raising=False)
    start, end = clock.day_bounds(date(2026, 5, 10))
    assert start.astimezone(UTC) == datetime(2026, 5, 10, 3, tzinfo=UTC)
    assert end.astimezone(UTC) == datetime(2026, 5, 11, 3, tzinfo=UTC)


def test_timezone_is_configurable(monkeypatch):
    monkeypatch.setenv("APP_TIMEZONE", "Asia/Tokyo")
    start, _ = clock.day_bounds(date(2026, 5, 10))
    assert start.astimezone(UTC) == datetime(2026, 5, 9, 15, tzinfo=UTC)
