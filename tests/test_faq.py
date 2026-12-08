import pytest

from nimbo.faq import terms

# --- Normalization ---


def test_case_and_accents_do_not_matter() -> None:
    assert terms("Pérdida") == terms("perdida") == terms("PERDIDA")
    assert terms("Pérdida") == terms("perdi")


def test_numbers_are_kept_whole() -> None:
    assert terms("0800-555-6462") == {"0800", "555", "6462"}


def test_a_phrase_of_only_stopwords_has_no_terms() -> None:
    assert terms("¿Qué es lo que tengo que hacer?") == set()


def test_stopwords_are_dropped_and_topic_words_are_kept() -> None:
    assert terms("Me robaron la tarjeta") == {"rob", "tarjet"}


@pytest.mark.parametrize(
    ("question_word", "faq_word"),
    [
        ("robaron", "robo"),  # past tense / noun
        ("perdí", "pérdida"),  # past tense / noun, with accents
        ("perdiste", "perdí"),  # two past tense forms
        ("bloqueo", "bloqueala"),  # noun / verb with an attached pronoun
        ("bloquear", "bloqueala"),  # infinitive / verb with an attached pronoun
        ("bloquearlas", "bloquear"),  # plural attached pronoun "las"
        ("bloquearlos", "bloquear"),  # plural attached pronoun "los"
        ("transferir", "transferencias"),  # infinitive / plural noun
        ("tarjeta", "tarjetas"),  # singular / plural
        ("sucursal", "sucursales"),  # singular / plural ending in -les
    ],
)
def test_word_variations_share_a_term(question_word: str, faq_word: str) -> None:
    assert terms(question_word) == terms(faq_word)


@pytest.mark.parametrize("word", ["oro", "mes", "ars", "usd"])
def test_short_words_are_not_cut(word: str) -> None:
    # Removing a suffix would leave fewer than 3 letters ("oro" -> "or").
    assert terms(word) == {word}


@pytest.mark.parametrize(("word", "expected"), [("sala", "sal"), ("malo", "mal")])
def test_short_words_ending_in_la_or_lo_are_not_read_as_verb_plus_pronoun(
    word: str, expected: str
) -> None:
    # Only the final vowel goes; reading "-la"/"-lo" as a pronoun would leave "sa" and "ma".
    assert terms(word) == {expected}


def test_different_words_stay_different() -> None:
    assert terms("robo") != terms("oro")
    assert terms("tarjeta") != terms("transferencia")
