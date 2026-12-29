"""Daily targets from a user profile (Mifflin-St Jeor)."""

SEDENTARY_FACTOR = 1.2
GOAL_ADJUSTMENT_KCAL = {"lose": -300, "maintain": 0, "gain": 300}

# Commonly cited minimum intake without medical supervision. A deficit never
# pushes the target below it.
MIN_DEFICIT_KCAL = {"F": 1200, "M": 1500}


def calculate_targets(
    weight_kg: float,
    height_cm: int,
    age: int,
    sex: str,
    goal: str,
) -> dict:
    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if sex == "M" else -161)
    tdee = bmr * SEDENTARY_FACTOR
    calories = tdee + GOAL_ADJUSTMENT_KCAL[goal]
    if goal == "lose":
        # Someone who already burns less than the floor gets maintenance, not a surplus.
        calories = max(calories, min(tdee, MIN_DEFICIT_KCAL[sex]))

    return {
        "target_calories": round(calories, 2),
        "target_protein": round(calories * 0.30 / 4, 2),
        "target_carbs": round(calories * 0.40 / 4, 2),
        "target_fat": round(calories * 0.30 / 9, 2),
    }
