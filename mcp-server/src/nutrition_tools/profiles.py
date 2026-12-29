"""User profiles and their daily targets."""

from .calculator import calculate_targets
from .db import get_conn
from .errors import ProfileNotFoundError
from .validation import normalize_phone, number_in_range

MACROS = ("calories", "protein", "carbs", "fat")

_COLUMNS = (
    "phone_number, weight_kg, height_cm, age, sex, goal, "
    "target_calories, target_protein, target_carbs, target_fat"
)


def _to_dict(row: tuple) -> dict:
    phone, weight, height, age, sex, goal, *targets = row
    return {
        "phone_number": phone,
        "weight_kg": float(weight) if weight is not None else None,
        "height_cm": height,
        "age": age,
        "sex": sex,
        "goal": goal,
        **{
            f"target_{macro}": float(value) if value is not None else None
            for macro, value in zip(MACROS, targets, strict=True)
        },
    }


def save_user_profile(
    phone: str,
    weight_kg: float,
    height_cm: int,
    age: int,
    sex: str,
    goal: str,
) -> dict:
    phone = normalize_phone(phone)
    weight_kg = number_in_range("weight_kg", weight_kg, 20, 300)
    height_cm = int(number_in_range("height_cm", height_cm, 100, 250))
    age = int(number_in_range("age", age, 10, 120))
    if sex not in ("M", "F"):
        raise ValueError("sex must be 'M' or 'F'")
    if goal not in ("lose", "maintain", "gain"):
        raise ValueError("goal must be 'lose', 'maintain', or 'gain'")

    targets = calculate_targets(weight_kg, height_cm, age, sex, goal)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO users ({_COLUMNS})
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (phone_number) DO UPDATE SET
                weight_kg       = EXCLUDED.weight_kg,
                height_cm       = EXCLUDED.height_cm,
                age             = EXCLUDED.age,
                sex             = EXCLUDED.sex,
                goal            = EXCLUDED.goal,
                target_calories = EXCLUDED.target_calories,
                target_protein  = EXCLUDED.target_protein,
                target_carbs    = EXCLUDED.target_carbs,
                target_fat      = EXCLUDED.target_fat
            RETURNING {_COLUMNS}
            """,
            (
                phone,
                weight_kg,
                height_cm,
                age,
                sex,
                goal,
                *(targets[f"target_{macro}"] for macro in MACROS),
            ),
        )
        return _to_dict(cur.fetchone())


def get_user_profile(phone: str) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT {_COLUMNS} FROM users WHERE phone_number = %s",
            (normalize_phone(phone),),
        )
        row = cur.fetchone()
    return _to_dict(row) if row else None


def fetch_targets(cur, phone: str) -> dict | None:
    """Daily targets for an already normalized phone, or None without a profile."""
    cur.execute(
        "SELECT target_calories, target_protein, target_carbs, target_fat"
        " FROM users WHERE phone_number = %s",
        (phone,),
    )
    row = cur.fetchone()
    return {m: float(v or 0) for m, v in zip(MACROS, row, strict=True)} if row else None


def delete_user_data(phone: str) -> dict:
    """Erase the profile and every logged meal in one transaction."""
    phone = normalize_phone(phone)
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM meal_logs WHERE phone_number = %s", (phone,))
        meals = cur.rowcount
        cur.execute("DELETE FROM users WHERE phone_number = %s", (phone,))
        if cur.rowcount == 0:
            raise ProfileNotFoundError()
    return {"deleted_profile": True, "deleted_meals": meals}
