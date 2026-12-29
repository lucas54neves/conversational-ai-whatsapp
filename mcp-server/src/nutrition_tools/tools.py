"""Public surface of the nutrition domain, independent of MCP."""

from .meals import delete_meal, list_meals, save_meals, update_meal
from .profiles import delete_user_data, get_user_profile, save_user_profile
from .search import search_food
from .summaries import get_daily_summary, get_weekly_history

__all__ = [
    "delete_meal",
    "delete_user_data",
    "get_daily_summary",
    "get_user_profile",
    "get_weekly_history",
    "list_meals",
    "save_meals",
    "save_user_profile",
    "search_food",
    "update_meal",
]
