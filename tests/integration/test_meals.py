import psycopg2
import pytest
from nutrition_tools import tools
from nutrition_tools.errors import NotFoundError, ProfileNotFoundError

PHONE = "+5511900000001"
OTHER = "+5511900000002"
RICE = {"food_name": "Arroz branco cozido", "taco_food_id": 2, "quantity_g": 100}
WHEY = {
    "food_name": "Whey",
    "quantity_g": 30,
    "calories_per_100g": 400,
    "protein_per_100g": 80,
    "carbs_per_100g": 8,
    "fat_per_100g": 6,
}


@pytest.fixture(autouse=True)
def profiles():
    for phone in (PHONE, OTHER):
        tools.save_user_profile(phone, 80, 180, 30, "M", "maintain")


def _log_at(db_url: str, instant: str) -> None:
    [meal] = tools.save_meals(PHONE, [RICE])
    conn = psycopg2.connect(db_url)
    with conn, conn.cursor() as cur:
        cur.execute("UPDATE meal_logs SET logged_at = %s WHERE id = %s", (instant, meal["id"]))
    conn.close()


def test_late_dinner_counts_for_the_local_day(db_url, monkeypatch):
    monkeypatch.setenv("APP_TIMEZONE", "America/Sao_Paulo")
    _log_at(db_url, "2026-05-10 22:00-03")  # already May 11 in UTC
    assert tools.get_daily_summary(PHONE, "2026-05-10")["consumed"]["calories"] == 128
    assert tools.get_daily_summary(PHONE, "2026-05-11")["consumed"]["calories"] == 0
    [meal] = tools.list_meals(PHONE, "2026-05-10")
    assert meal["logged_at"].startswith("2026-05-10T22:00")


def test_weekly_history_uses_the_local_day(db_url, monkeypatch):
    from datetime import date

    from nutrition_tools import clock

    monkeypatch.setenv("APP_TIMEZONE", "America/Sao_Paulo")
    monkeypatch.setattr(clock, "today", lambda: date(2026, 5, 12))
    _log_at(db_url, "2026-05-10 22:00-03")
    by_day = {d["date"]: d["consumed"]["calories"] for d in tools.get_weekly_history(PHONE)}
    assert by_day["2026-05-10"] == 128
    assert by_day["2026-05-11"] == 0


@pytest.mark.parametrize("quantity", [0, -500, float("nan"), 5001, None, "muito"])
def test_impossible_quantities_are_rejected(quantity):
    with pytest.raises(ValueError, match="quantity_g"):
        tools.save_meals(PHONE, [{**RICE, "quantity_g": quantity}])
    assert tools.list_meals(PHONE) == []


def test_logging_without_profile_asks_for_onboarding():
    with pytest.raises(ProfileNotFoundError):
        tools.save_meals("+5511900000009", [RICE])


def test_manual_macros_for_foods_missing_from_taco():
    [meal] = tools.save_meals(PHONE, [WHEY])
    assert (meal["calories"], meal["protein"], meal["fat"]) == (120.0, 24.0, 1.8)


def test_manual_macros_must_be_complete_and_plausible():
    with pytest.raises(ValueError, match="fat_per_100g"):
        tools.save_meals(PHONE, [{**WHEY, "fat_per_100g": None}])
    with pytest.raises(ValueError, match="more than 100g"):
        tools.save_meals(PHONE, [{**WHEY, "carbs_per_100g": 90}])


def test_update_rescales_macros_without_compounding_rounding():
    [rice, whey] = tools.save_meals(PHONE, [{**RICE, "quantity_g": 1}, WHEY])
    assert tools.update_meal(PHONE, rice["id"], 200)["calories"] == 256.0
    assert tools.update_meal(PHONE, whey["id"], 60)["protein"] == 48.0


def test_delete_returns_the_removed_meal():
    [meal] = tools.save_meals(PHONE, [RICE])
    assert tools.delete_meal(PHONE, meal["id"]) == meal
    assert tools.list_meals(PHONE) == []


def test_users_cannot_touch_each_others_meals():
    [meal] = tools.save_meals(PHONE, [RICE])
    with pytest.raises(NotFoundError):
        tools.update_meal(OTHER, meal["id"], 1)
    with pytest.raises(NotFoundError):
        tools.delete_meal(OTHER, meal["id"])
    assert tools.list_meals(PHONE) == [meal]


def test_phone_spellings_reach_the_same_user():
    tools.save_meals("5511900000001", [RICE])
    assert len(tools.list_meals("55 11 90000-0001")) == 1


def test_erasure_removes_only_that_user():
    tools.save_meals(PHONE, [RICE, WHEY])
    tools.save_meals(OTHER, [RICE])
    assert tools.delete_user_data(PHONE) == {"deleted_profile": True, "deleted_meals": 2}
    assert tools.get_user_profile(PHONE) is None
    assert len(tools.list_meals(OTHER)) == 1
    with pytest.raises(ProfileNotFoundError):
        tools.delete_user_data(PHONE)
