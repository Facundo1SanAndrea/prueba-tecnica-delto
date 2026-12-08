"""The Retriever contract: the same tests run against every implementation.

Only what the interface promises is checked here. The questions use exact
words of the sections, so any implementation must find them, with or without
accents removal, stopwords or suffix removal.
"""

from pathlib import Path

import pytest

# fakes.py lives next to this file. pytest puts the tests/ folder on sys.path
# because tests/ is not a package (it has no __init__.py).
from fakes import FakeRetriever

from nimbo.faq import FaqSection, KeywordRetriever, Retriever

# (source, title, text). Three sections mention "tarjeta"; only "Cuotas" also
# mentions "cuota", and it is not the first one, so an unsorted result fails.
SECTIONS = [
    ("avisos.md", "Avisos", "La tarjeta llega pronto."),
    ("cuotas.md", "Cuotas", "La cuota de la tarjeta."),
    ("pagos.md", "Pagos", "Pagar la tarjeta."),
]


@pytest.fixture(params=["keyword", "fake"])
def retriever(request: pytest.FixtureRequest, tmp_path: Path) -> Retriever:
    """Each implementation, built over the same three sections."""
    if request.param == "fake":
        return FakeRetriever(SECTIONS)
    for source, title, text in SECTIONS:
        (tmp_path / source).write_text(f"# {title}\n\n{text}\n", encoding="utf-8")
    return KeywordRetriever(tmp_path)


def test_a_matching_question_gives_at_least_one_result(retriever: Retriever) -> None:
    results = retriever.search("tarjeta")

    assert results
    assert all(isinstance(result, FaqSection) for result in results)


def test_every_result_has_a_score_above_zero(retriever: Retriever) -> None:
    results = retriever.search("cuota tarjeta")

    assert all(result.score > 0 for result in results)


def test_results_come_best_first(retriever: Retriever) -> None:
    results = retriever.search("cuota tarjeta")
    scores = [result.score for result in results]

    assert scores == sorted(scores, reverse=True)
    # Guard on the data: with equal scores the check above would prove nothing.
    assert scores[0] > scores[-1]
    assert results[0].title == "Cuotas"


@pytest.mark.parametrize("limit", [1, 2])
def test_never_more_results_than_the_limit(retriever: Retriever, limit: int) -> None:
    # All three sections match "tarjeta", so the limit has something to cut.
    assert len(retriever.search("tarjeta", limit=limit)) == limit


@pytest.mark.parametrize("query", ["xilofon", ""])
def test_no_match_gives_an_empty_list(retriever: Retriever, query: str) -> None:
    assert retriever.search(query) == []


@pytest.mark.parametrize("limit", [0, -1])
@pytest.mark.parametrize("query", ["tarjeta", "xilofon"])
def test_a_limit_below_one_raises_value_error(retriever: Retriever, query: str, limit: int) -> None:
    with pytest.raises(ValueError):
        retriever.search(query, limit=limit)
