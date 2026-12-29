"""Food lookup over the TACO table.

Queries go through up to three stages, stopping at the first that matches:

1. `exact`   - every query term is in the food name (accent-insensitive, stemmed).
2. `fuzzy`   - as above, after correcting unknown words to the closest TACO word.
3. `partial` - only some terms match, but the leading one does.

The stage is returned as `match` so the agent knows when to double-check
with the user instead of silently logging a different food.
"""

import re
import unicodedata

from .db import get_conn

MAX_RESULTS = 5

# Everyday names -> TACO vocabulary. Keys and values are in normalized form.
# Only add entries for foods TACO really contains.
ALIASES = {
    "arroz branco": "arroz tipo 1",
    "batata frita": "batata inglesa frita",
    "carne de sol": "carne seca",
    "coca cola": "refrigerante tipo cola",
    "coca": "refrigerante tipo cola",
    "guarana": "refrigerante tipo guarana",
    "pao de sal": "pao trigo frances",
    "pao frances": "pao trigo frances",
    "pao de forma": "pao trigo forma",
    "macaxeira": "mandioca",
    "aipim": "mandioca",
    "miojo": "macarrao instantaneo",
    "ovos": "ovo",
    "mussarela": "mozarela",
    "mucarela": "mozarela",
    "strogonoff": "estrogonofe",
    "bacon": "toucinho",
    "maca": "maca fuji",
}

_ALIAS_RE = re.compile(r"\b(" + "|".join(sorted(ALIASES, key=len, reverse=True)) + r")\b")

# Forms people rarely mean unless they say so: (pattern, ranking weight).
# A pattern is ignored when the query itself mentions it ("arroz cru").
_FORM_WEIGHTS = (
    (r"\m(cru|crua|crus|cruas)\M", 1),
    (r"\m(po|instantaneo|industrializada)\M", 1),
    (r"\m(coracao|figado|bucho|lingua|moela)\M", 1),
    (r"\m(clara|gema|codorna)\M", 1),
    # Processed derivatives lose even to the raw food: "banana" is the fruit.
    (r"\m(doce|extrato|pure|molho|farofa|suco|polpa|calda)\M", 2),
    # Plain cooking wins over elaborate dishes sharing the same head word.
    (r"\m(cozid[oa]|grelhad[oa]|assad[oa])\M", -1),
)

_RANKED_MATCHES = """
    SELECT id, name, calories, protein, carbs, fat
    FROM taco_foods
    WHERE search_vector @@ %(tsquery)s::tsquery
    ORDER BY
        -- Stems collide once accents are gone ("figado" and "figo" share one).
        (SELECT count(*) FROM unnest(%(terms)s::text[]) t
          WHERE t = ANY (string_to_array(search_name, ' '))) DESC,
        -- TACO names read "Head, qualifier, qualifier": the first word is the food.
        to_tsvector('portuguese', split_part(search_name, ' ', 1)) @@ %(any)s::tsquery DESC,
        (SELECT count(*) FROM unnest(%(phrases)s::text[]) p
          WHERE search_name LIKE '%%' || p || '%%') DESC,
        (SELECT coalesce(sum(weight), 0)
         FROM unnest(%(forms)s::text[], %(weights)s::int[]) f(pattern, weight)
         WHERE search_name ~ pattern),
        ts_rank(search_vector, %(any)s::tsquery) DESC,
        length(name),
        id
    LIMIT %(limit)s
"""


def normalize(text: str) -> str:
    """Python twin of the `food_normalize` SQL function."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text).strip()


def expand_aliases(normalized: str) -> str:
    return _ALIAS_RE.sub(lambda m: ALIASES[m.group(1)], normalized)


def _max_typos(word: str) -> int:
    if len(word) < 4:
        return 0
    return 1 if len(word) < 6 else 2


def _correct_typos(cur, terms: list[str]) -> list[str]:
    """Replace words absent from TACO with the closest word that is present."""
    corrected = []
    for term in terms:
        budget = _max_typos(term)
        if budget:
            cur.execute(
                """
                SELECT EXISTS (SELECT 1 FROM taco_foods
                               WHERE search_vector @@ plainto_tsquery('portuguese', %s))
                """,
                (term,),
            )
            if not cur.fetchone()[0]:
                cur.execute(
                    """
                    SELECT word
                    FROM (SELECT DISTINCT unnest(string_to_array(search_name, ' ')) AS word
                          FROM taco_foods) vocabulary
                    WHERE length(word) >= 4
                      AND (levenshtein(word, %(term)s) <= 1
                           -- Two edits reach unrelated words; demand the same initial.
                           OR (left(word, 1) = left(%(term)s, 1)
                               AND levenshtein(word, %(term)s) <= %(budget)s))
                    ORDER BY levenshtein(word, %(term)s), word
                    LIMIT 1
                    """,
                    {"term": term, "budget": budget},
                )
                row = cur.fetchone()
                term = row[0] if row else term
        corrected.append(term)
    return corrected


def _tsquery(cur, text: str) -> str:
    cur.execute("SELECT plainto_tsquery('portuguese', %s)::text", (text,))
    return cur.fetchone()[0]


def _ranked(cur, terms: list[str], *, require_all: bool) -> list[tuple]:
    text = " ".join(terms)
    all_terms = _tsquery(cur, text)
    if not all_terms:  # only stopwords
        return []
    any_term = all_terms.replace("&", "|")
    if require_all:
        tsquery = all_terms
    else:
        head = next(filter(None, (_tsquery(cur, term) for term in terms)))
        tsquery = f"{head} & ({any_term})"

    forms = [
        (pattern, weight)
        for pattern, weight in _FORM_WEIGHTS
        if not re.search(re.sub(r"\\[mM]", r"\\b", pattern), text)
    ]
    cur.execute(
        _RANKED_MATCHES,
        {
            "tsquery": tsquery,
            "any": any_term,
            "terms": terms,
            # "sem"/"com" are stopwords, yet "sem gordura" flips the meaning.
            "phrases": re.findall(r"\b(?:sem|com) \w+", text),
            "forms": [pattern for pattern, _ in forms],
            "weights": [weight for _, weight in forms],
            "limit": MAX_RESULTS,
        },
    )
    return cur.fetchall()


def search_food(query: str) -> list[dict]:
    terms = expand_aliases(normalize(query)).split()
    if not terms:
        raise ValueError("query must contain a food name")

    with get_conn() as conn, conn.cursor() as cur:
        match = "exact"
        rows = _ranked(cur, terms, require_all=True)
        if not rows:
            corrected = _correct_typos(cur, terms)
            if corrected != terms:
                match, terms = "fuzzy", corrected
                rows = _ranked(cur, terms, require_all=True)
        if not rows:
            match = "partial"
            rows = _ranked(cur, terms, require_all=False)

    return [
        {
            "id": row[0],
            "name": row[1],
            "calories_per_100g": float(row[2] or 0),
            "protein_per_100g": float(row[3] or 0),
            "carbs_per_100g": float(row[4] or 0),
            "fat_per_100g": float(row[5] or 0),
            "match": match,
        }
        for row in rows
    ]
