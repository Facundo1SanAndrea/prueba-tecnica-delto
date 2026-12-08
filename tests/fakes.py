"""Test doubles shared by the tests: the contract tests and, later, the agent's tests."""

import re

from nimbo.faq import DEFAULT_RESULTS_LIMIT, FaqSection

_WORD = re.compile(r"\w+")


class FakeRetriever:
    """A minimal Retriever over fixed (source, title, text) sections.

    The score of a section is how many distinct words of the query appear in
    its title or text, compared exactly (only lowercased). No accents removal,
    no stopwords, no suffixes: just enough to honor the Retriever contract.
    """

    def __init__(self, sections: list[tuple[str, str, str]]) -> None:
        self._sections = sections

    def search(self, query: str, limit: int = DEFAULT_RESULTS_LIMIT) -> list[FaqSection]:
        if limit < 1:
            raise ValueError(f"limit must be at least 1, got {limit}")
        query_words = _words(query)
        results = [
            FaqSection(source, title, text, score)
            for source, title, text in self._sections
            if (score := len(query_words & _words(f"{title} {text}"))) > 0
        ]
        results.sort(key=lambda result: result.score, reverse=True)
        return results[:limit]


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))
