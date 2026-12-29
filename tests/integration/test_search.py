"""Search quality against the full TACO table.

The rest of the suite uses three hand-named foods, which hid that common
queries found nothing in the real data. These tests load the real CSV.
"""

import re
from pathlib import Path

import psycopg2
import pytest
import yaml
from nutrition_tools import tools
from nutrition_tools.search import ALIASES, normalize

CASES = yaml.safe_load(
    (Path(__file__).parent / "data" / "search_cases.yaml").read_text(encoding="utf-8")
)
MIN_TOP1 = 0.95


@pytest.fixture
def full_taco(db_url, seed_module):
    conn = psycopg2.connect(db_url)
    with conn, conn.cursor() as cur:
        cur.execute("TRUNCATE taco_foods CASCADE")
    seed_module.seed_taco(conn)
    yield conn
    conn.close()


def _misses(limit: int) -> list[str]:
    misses = []
    for case in CASES:
        names = [food["name"] for food in tools.search_food(case["query"])]
        if case.get("none"):
            ok = not names
        else:
            ok = any(re.search(case["expect"], name, re.IGNORECASE) for name in names[:limit])
        if not ok:
            misses.append(f"{case['query']!r} -> {names[:3]}")
    return misses


def test_relevance(full_taco):
    in_top5, at_top1 = _misses(5), _misses(1)
    assert not in_top5, "relevant food not returned at all:\n" + "\n".join(in_top5)
    top1 = 1 - len(at_top1) / len(CASES)
    assert top1 >= MIN_TOP1, f"top-1 accuracy {top1:.0%}:\n" + "\n".join(at_top1)


def test_every_alias_points_to_an_existing_food(full_taco):
    dead = [a for a in ALIASES if not tools.search_food(a) or _match(a) != "exact"]
    assert dead == []


def _match(query: str) -> str:
    return tools.search_food(query)[0]["match"]


def test_match_quality_is_reported(full_taco):
    assert _match("arroz integral") == "exact"
    assert _match("aroz integral") == "fuzzy"
    assert _match("macarrão cozido") == "partial"  # TACO only has it raw


def test_python_and_sql_normalization_agree(full_taco):
    with full_taco.cursor() as cur:
        cur.execute("SELECT name, search_name FROM taco_foods")
        assert [n for n, s in cur.fetchall() if normalize(n) != s] == []


@pytest.mark.parametrize("query", ["%", "'; DROP TABLE users; --", "a & | !", "100", "de"])
def test_hostile_or_meaningless_queries_do_not_break(full_taco, query):
    try:
        assert isinstance(tools.search_food(query), list)
    except ValueError as exc:
        assert "food name" in str(exc)
