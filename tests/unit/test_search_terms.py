import pytest
from nutrition_tools.search import ALIASES, expand_aliases, normalize


def test_normalize_strips_accents_case_and_punctuation():
    assert normalize("  Lingüiça, PÃO-de-queijo / açaí ") == "linguica pao de queijo acai"


def test_longest_alias_wins_and_only_whole_words_match():
    assert expand_aliases("coca cola") == "refrigerante tipo cola"
    assert expand_aliases("cocada") == "cocada"


@pytest.mark.parametrize("alias", ALIASES)
def test_alias_keys_are_reachable(alias):
    # A key that is not in normalized form could never match a query.
    assert normalize(alias) == alias
