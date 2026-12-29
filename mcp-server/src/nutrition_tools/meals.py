"""Logging and correcting meals."""

from . import clock
from .db import get_conn
from .errors import NotFoundError, ProfileNotFoundError
from .profiles import MACROS, fetch_targets
from .validation import MAX_QUANTITY_G, normalize_phone, number_in_range, parse_date

_COLUMNS = "id, food_name, quantity_g, calories, protein, carbs, fat, logged_at"

# Pure fat is ~900 kcal/100g; no food exceeds it.
_MANUAL_LIMITS = {"calories": 900, "protein": 100, "carbs": 100, "fat": 100}


def _to_dict(row: tuple) -> dict:
    meal_id, food_name, *numbers, logged_at = row
    return {
        "id": meal_id,
        "food_name": food_name,
        **{k: float(v) for k, v in zip(("quantity_g", *MACROS), numbers, strict=True)},
        "logged_at": logged_at.astimezone(clock.timezone()).isoformat(),
    }


def _manual_macros(item: dict) -> list[float]:
    missing = [f"{m}_per_100g" for m in MACROS if item.get(f"{m}_per_100g") is None]
    if missing:
        raise ValueError(f"items without taco_food_id must include {', '.join(missing)}")
    per_100g = [
        number_in_range(f"{m}_per_100g", item[f"{m}_per_100g"], 0, _MANUAL_LIMITS[m])
        for m in MACROS
    ]
    if sum(per_100g[1:]) > 100:
        raise ValueError("protein, carbs and fat cannot add up to more than 100g per 100g")
    return per_100g


def _taco_macros(cur, food_id: object) -> tuple[int, list[float]]:
    food_id = int(number_in_range("taco_food_id", food_id, 1, 2**31 - 1))
    cur.execute("SELECT calories, protein, carbs, fat FROM taco_foods WHERE id = %s", (food_id,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"Food with id {food_id} not found")
    return food_id, [float(v or 0) for v in row]


def save_meals(phone: str, items: list[dict]) -> list[dict]:
    """Log one or more foods atomically.

    Each item has `food_name`, `quantity_g` and either a `taco_food_id` or
    the four `<macro>_per_100g` values supplied by the user. All inserts
    share one transaction: if any item is invalid, none are committed.
    """
    phone = normalize_phone(phone)
    if not items:
        raise ValueError("items must contain at least one entry")

    saved = []
    with get_conn() as conn, conn.cursor() as cur:
        if fetch_targets(cur, phone) is None:
            raise ProfileNotFoundError()
        for item in items:
            food_name = str(item.get("food_name") or "").strip()
            if not food_name:
                raise ValueError("food_name is required")
            quantity_g = number_in_range("quantity_g", item.get("quantity_g"), 1, MAX_QUANTITY_G)
            if item.get("taco_food_id") is not None:
                food_id, per_100g = _taco_macros(cur, item["taco_food_id"])
            else:
                food_id, per_100g = None, _manual_macros(item)

            cur.execute(
                f"""
                INSERT INTO meal_logs (phone_number, food_name, taco_food_id, quantity_g,
                                       calories, protein, carbs, fat)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {_COLUMNS}
                """,
                (
                    phone,
                    food_name,
                    food_id,
                    quantity_g,
                    *(round(value * quantity_g / 100, 2) for value in per_100g),
                ),
            )
            saved.append(_to_dict(cur.fetchone()))
    return saved


def list_meals(phone: str, date_str: str | None = None) -> list[dict]:
    phone = normalize_phone(phone)
    start, end = clock.day_bounds(parse_date(date_str) if date_str else clock.today())
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {_COLUMNS} FROM meal_logs
            WHERE phone_number = %s AND logged_at >= %s AND logged_at < %s
            ORDER BY logged_at, id
            """,
            (phone, start, end),
        )
        return [_to_dict(row) for row in cur.fetchall()]


def update_meal(phone: str, meal_id: int, quantity_g: float) -> dict:
    """Change a logged quantity, rescaling its macros.

    Scoped by phone: another user's meal id behaves as if it did not exist.
    """
    phone = normalize_phone(phone)
    quantity_g = number_in_range("quantity_g", quantity_g, 1, MAX_QUANTITY_G)
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT quantity_g, taco_food_id, calories, protein, carbs, fat
            FROM meal_logs WHERE id = %s AND phone_number = %s FOR UPDATE
            """,
            (meal_id, phone),
        )
        row = cur.fetchone()
        if row is None:
            raise NotFoundError(f"meal {meal_id} not found for this user")
        old_quantity, food_id, *logged = row
        if food_id is not None:
            # Recompute from the source so repeated edits do not compound rounding.
            _, per_100g = _taco_macros(cur, food_id)
            macros = [round(v * quantity_g / 100, 2) for v in per_100g]
        else:
            macros = [round(float(v) * quantity_g / float(old_quantity), 2) for v in logged]
        cur.execute(
            f"""
            UPDATE meal_logs SET quantity_g = %s, calories = %s, protein = %s, carbs = %s, fat = %s
            WHERE id = %s RETURNING {_COLUMNS}
            """,
            (quantity_g, *macros, meal_id),
        )
        return _to_dict(cur.fetchone())


def delete_meal(phone: str, meal_id: int) -> dict:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"DELETE FROM meal_logs WHERE id = %s AND phone_number = %s RETURNING {_COLUMNS}",
            (meal_id, normalize_phone(phone)),
        )
        row = cur.fetchone()
    if row is None:
        raise NotFoundError(f"meal {meal_id} not found for this user")
    return _to_dict(row)
