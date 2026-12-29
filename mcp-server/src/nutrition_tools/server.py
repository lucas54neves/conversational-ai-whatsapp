import logging
import os
from typing import Annotated, NotRequired

import uvicorn
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from typing_extensions import TypedDict

from . import db
from . import tools as t
from .errors import mcp_safe

logger = logging.getLogger(__name__)

mcp = FastMCP("nutrition-tools")

# Allowed values are advertised in the schema but enforced in the domain layer,
# so violations reach the agent as a classified `validation_error`.
Sex = Annotated[str, Field(json_schema_extra={"enum": ["M", "F"]})]
Goal = Annotated[str, Field(json_schema_extra={"enum": ["lose", "maintain", "gain"]})]


class MealItem(TypedDict):
    food_name: str
    quantity_g: float
    taco_food_id: NotRequired[int | None]
    calories_per_100g: NotRequired[float | None]
    protein_per_100g: NotRequired[float | None]
    carbs_per_100g: NotRequired[float | None]
    fat_per_100g: NotRequired[float | None]


# `@mcp_safe` must remain BELOW `@mcp.tool()` on every tool: Python applies
# decorators bottom-up, so `mcp.tool` registers the already-wrapped function.
# Reversing the order would let raw psycopg2 errors escape to the agent.
@mcp.tool()
@mcp_safe
def search_food(query: str) -> list[dict]:
    """Search for foods in the TACO Brazilian food database.

    Returns up to 5 candidates, best first, with macros per 100g. Use the
    returned id as `taco_food_id` when calling save_meals.
    `match` is 'exact', 'fuzzy' (a typo was corrected) or 'partial' (only some
    words matched). For anything but 'exact', confirm the food with the user.
    An empty list means TACO does not have the food.
    """
    return t.search_food(query)


@mcp.tool()
@mcp_safe
def save_user_profile(
    phone: str,
    weight_kg: float,
    height_cm: int,
    age: int,
    sex: Sex,
    goal: Goal,
) -> dict:
    """Save or update a user profile and calculate daily macro targets.

    sex must be 'M' or 'F'.
    goal must be 'lose', 'maintain', or 'gain'.
    Targets are calculated via Mifflin-St Jeor with sedentary activity factor (x1.2).
    """
    return t.save_user_profile(phone, weight_kg, height_cm, age, sex, goal)


@mcp.tool()
@mcp_safe
def get_user_profile(phone: str) -> dict | None:
    """Retrieve a user profile and daily targets.

    Returns None when the user has no profile — this must trigger the onboarding flow.
    """
    return t.get_user_profile(phone)


@mcp.tool()
@mcp_safe
def save_meals(phone: str, items: list[MealItem]) -> list[dict]:
    """Log one or more meals atomically for a user.

    Each item needs `food_name`, `quantity_g` and either `taco_food_id` (from
    search_food) or, for foods missing from TACO, all four of
    `calories_per_100g`, `protein_per_100g`, `carbs_per_100g` and
    `fat_per_100g` as informed by the user.
    All inserts share a single transaction — if any item is invalid, nothing
    is committed. Only call this after the user has confirmed the meal summary.
    """
    return t.save_meals(phone, items)


@mcp.tool()
@mcp_safe
def list_meals(phone: str, date: str | None = None) -> list[dict]:
    """List the individual meals logged on a day, with their ids.

    date format: YYYY-MM-DD. Defaults to today when omitted.
    Call this to find the `meal_id` before update_meal or delete_meal.
    """
    return t.list_meals(phone, date)


@mcp.tool()
@mcp_safe
def update_meal(phone: str, meal_id: int, quantity_g: float) -> dict:
    """Correct the quantity of a logged meal; macros are recalculated.

    To change the food itself, delete the meal and log the right one.
    """
    return t.update_meal(phone, meal_id, quantity_g)


@mcp.tool()
@mcp_safe
def delete_meal(phone: str, meal_id: int) -> dict:
    """Delete one logged meal and return it, so it can be named to the user."""
    return t.delete_meal(phone, meal_id)


@mcp.tool()
@mcp_safe
def get_daily_summary(phone: str, date: str | None = None) -> dict | None:
    """Get a user's daily meal totals vs. targets.

    date format: YYYY-MM-DD. Defaults to today when omitted.
    Returns consumed amounts, targets, and percentage progress per macro.
    Returns None when the user has no profile — route to onboarding.
    """
    return t.get_daily_summary(phone, date)


@mcp.tool()
@mcp_safe
def get_weekly_history(phone: str) -> list[dict] | None:
    """Get the last 7 days of daily summaries for a user.

    Returns daily totals for calories and macros for each of the past 7 days.
    Returns None when the user has no profile — route to onboarding.
    """
    return t.get_weekly_history(phone)


@mcp.tool()
@mcp_safe
def delete_user_data(phone: str) -> dict:
    """Permanently erase the user's profile and entire meal history.

    Irreversible. Only call this when the user asked for their data to be
    erased AND confirmed after being told it cannot be undone.
    """
    return t.delete_user_data(phone)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request: Request) -> JSONResponse:
    """Readiness: the server is only useful if it can reach a seeded database."""
    try:
        with db.get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT EXISTS (SELECT 1 FROM taco_foods)")
            ready = cur.fetchone()[0]
    except Exception:
        logger.exception("health check failed")
        return JSONResponse({"status": "unavailable"}, status_code=503)
    if not ready:
        return JSONResponse({"status": "taco_foods is empty"}, status_code=503)
    return JSONResponse({"status": "ok"})


def main() -> None:
    db.init_pool()
    uvicorn.run(
        mcp.sse_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8000)),
    )


if __name__ == "__main__":
    main()
