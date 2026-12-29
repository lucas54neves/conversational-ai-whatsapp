"""Input checks shared by the tools.

Arguments are produced by a language model, so nothing is assumed about
them. Every failure is a `ValueError` whose message the agent can relay.
"""

import math
import re
from datetime import date

MAX_QUANTITY_G = 5000


def normalize_phone(phone: str) -> str:
    """Return `+<digits>`, accepting WhatsApp JIDs and formatted numbers."""
    local_part = re.split(r"[@:]", str(phone), maxsplit=1)[0]
    digits = re.sub(r"\D", "", local_part)
    if not 8 <= len(digits) <= 15:
        raise ValueError("phone must be an international number with 8 to 15 digits")
    return f"+{digits}"


def number_in_range(name: str, value: object, low: float, high: float) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    # The chained comparison is also False for NaN.
    if not (math.isfinite(number) and low <= number <= high):
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return number


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("date must be formatted as YYYY-MM-DD") from None
