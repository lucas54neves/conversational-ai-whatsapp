-- Accent-insensitive food search.
--
-- TACO spells foods formally ("Lingüiça", "Feijão, carioca, cozido") while
-- users type "linguica" and "feijao". Both sides are reduced to the same
-- normalized form before stemming, and the result is stored so lookups stay
-- on an index.
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS fuzzystrmatch;

-- `unaccent(text)` is only STABLE because its dictionary could be altered.
-- Naming the dictionary explicitly lets us declare the wrapper IMMUTABLE,
-- which generated columns require. Keep in sync with search.normalize().
CREATE OR REPLACE FUNCTION food_normalize(value TEXT) RETURNS TEXT
    LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$
    SELECT trim(regexp_replace(
        lower(public.unaccent('public.unaccent'::regdictionary, value)),
        '[^a-z0-9]+', ' ', 'g'))
$$;

ALTER TABLE taco_foods
    ADD COLUMN search_name TEXT
        GENERATED ALWAYS AS (food_normalize(name)) STORED,
    ADD COLUMN search_vector TSVECTOR
        GENERATED ALWAYS AS (to_tsvector('portuguese', food_normalize(name))) STORED;

CREATE INDEX taco_foods_search_vector_idx ON taco_foods USING GIN (search_vector);
DROP INDEX IF EXISTS taco_foods_name_fts_idx;

-- TACO derives carbs by difference, which leaves a few values just below zero.
UPDATE taco_foods SET carbs = 0 WHERE carbs < 0;
