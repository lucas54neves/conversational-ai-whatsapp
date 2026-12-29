-- Store every phone number as "+<digits>" so "+55 11 9..." and "5511 9..."
-- resolve to the same user. When both spellings already exist, the most
-- recently created profile wins and the meal history is merged.
CREATE TEMP TABLE phone_map ON COMMIT DROP AS
    SELECT phone_number AS old_phone,
           '+' || regexp_replace(phone_number, '\D', '', 'g') AS new_phone
    FROM users
    WHERE phone_number ~ '\d';

INSERT INTO users (phone_number, weight_kg, height_cm, age, sex, goal,
                   target_calories, target_protein, target_carbs, target_fat, created_at)
    SELECT DISTINCT ON (m.new_phone)
           m.new_phone, u.weight_kg, u.height_cm, u.age, u.sex, u.goal,
           u.target_calories, u.target_protein, u.target_carbs, u.target_fat, u.created_at
    FROM phone_map m JOIN users u ON u.phone_number = m.old_phone
    ORDER BY m.new_phone, u.created_at DESC NULLS LAST
ON CONFLICT (phone_number) DO UPDATE SET
    weight_kg = EXCLUDED.weight_kg, height_cm = EXCLUDED.height_cm,
    age = EXCLUDED.age, sex = EXCLUDED.sex, goal = EXCLUDED.goal,
    target_calories = EXCLUDED.target_calories, target_protein = EXCLUDED.target_protein,
    target_carbs = EXCLUDED.target_carbs, target_fat = EXCLUDED.target_fat,
    created_at = EXCLUDED.created_at;

UPDATE meal_logs l SET phone_number = m.new_phone
    FROM phone_map m
    WHERE l.phone_number = m.old_phone AND m.old_phone <> m.new_phone;

DELETE FROM users u USING phone_map m
    WHERE u.phone_number = m.old_phone AND m.old_phone <> m.new_phone;

-- NOT VALID: enforced for new rows without failing on historical bad ones.
-- The upper bound also rejects 'NaN', which Postgres sorts above every number.
ALTER TABLE meal_logs
    ADD CONSTRAINT meal_logs_quantity_range
        CHECK (quantity_g > 0 AND quantity_g <= 5000) NOT VALID,
    ADD CONSTRAINT meal_logs_macros_non_negative
        CHECK (calories >= 0 AND protein >= 0 AND carbs >= 0 AND fat >= 0) NOT VALID;
