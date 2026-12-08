import codecs
import dataclasses
from pathlib import Path

import pytest

from nimbo.config import DATA_DIR_ENV_VAR
from nimbo.faq import (
    FaqSection,
    KeywordRetriever,
    _index_faq,
    read_faq_files,
    split_sections,
    terms,
)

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


# --- Loading and splitting the FAQ ---


def _sections(files: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """(file name, title, text) of every section of the given files, in order."""
    return [
        (name, title, text)
        for name, content in files
        for title, text in split_sections(name, content)
    ]


@pytest.fixture
def real_sections(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    return _sections(read_faq_files())


def test_the_real_faq_has_five_sections(real_sections: list[tuple[str, str, str]]) -> None:
    assert [(name, title) for name, title, _ in real_sections] == [
        ("atencion.md", "Atención al cliente"),
        ("seguridad.md", "Seguridad"),
        ("tarjetas.md", "Tarjetas"),
        ("tarjetas.md", "Tarjetas > Pérdida o robo"),
        ("transferencias.md", "Transferencias"),
    ]


def test_a_document_without_subheadings_is_one_section(
    real_sections: list[tuple[str, str, str]],
) -> None:
    attention = real_sections[0][2]

    for fact in ["de 9 a 18 hs", "0800-555-6462", "Sucursales", "número de gestión"]:
        assert fact in attention


def test_the_subsection_is_cut_off_from_the_document(
    real_sections: list[tuple[str, str, str]],
) -> None:
    cards, lost_or_stolen = real_sections[2][2], real_sections[3][2]

    # The table stays as markdown, and the text does not repeat the heading.
    assert "| Clásica | $3.200 | $800.000 |" in cards
    assert not cards.startswith("#")
    assert "Pérdida o robo" not in cards
    assert "de 8 a 20 hs" not in cards
    assert "de 8 a 20 hs" in lost_or_stolen
    assert "Bloquear" in lost_or_stolen


@pytest.mark.parametrize(
    "markdown",
    [
        "# Horarios\n## Sucursales\nDe lunes a viernes de 10 a 15 hs.\n",
        # The usual markdown layout: blank lines are not text either.
        "# Horarios\n\n## Sucursales\n\nDe lunes a viernes de 10 a 15 hs.\n\n",
    ],
)
def test_a_heading_without_text_gives_no_empty_section(markdown: str) -> None:
    assert split_sections("horarios.md", markdown) == [
        ("Horarios > Sucursales", "De lunes a viernes de 10 a 15 hs.")
    ]


def test_a_document_without_a_title_uses_the_file_name() -> None:
    assert split_sections("horarios.md", "Abrimos de 9 a 18 hs.\n") == [
        ("horarios", "Abrimos de 9 a 18 hs.")
    ]


def test_level_3_headings_stay_inside_the_text() -> None:
    markdown = "# Tarjetas\n### Oro\nLímite de $2.500.000.\n"

    assert split_sections("tarjetas.md", markdown) == [
        ("Tarjetas", "### Oro\nLímite de $2.500.000.")
    ]


def test_files_are_read_as_utf8(tmp_path: Path) -> None:
    content = "# Atención\n\nPérdida, año y número.\n"
    (tmp_path / "atencion.md").write_bytes(content.encode("utf-8"))

    assert read_faq_files(tmp_path) == [("atencion.md", content)]


SAMPLE_MARKDOWN = (
    "# Tarjetas\n\nLlega en 7 días.\nNo tiene costo.\n\n"
    "## Pérdida o robo\n\nBloqueala desde la app.\n"
)
SAMPLE_SECTIONS = [
    # Two lines on purpose: a stray \r inside the text would not be hidden by strip().
    ("Tarjetas", "Llega en 7 días.\nNo tiene costo."),
    ("Tarjetas > Pérdida o robo", "Bloqueala desde la app."),
]


def _indexed(faq_dir: Path) -> list[tuple[str, str]]:
    return [(section.title, section.text) for section in _index_faq(faq_dir)]


def test_windows_line_endings_give_the_same_sections(tmp_path: Path) -> None:
    content = SAMPLE_MARKDOWN.replace("\n", "\r\n").encode("utf-8")
    (tmp_path / "tarjetas.md").write_bytes(content)

    assert split_sections("tarjetas.md", SAMPLE_MARKDOWN) == SAMPLE_SECTIONS  # with \n
    assert _indexed(tmp_path) == SAMPLE_SECTIONS  # with \r\n


def test_a_leading_bom_gives_the_same_sections(tmp_path: Path) -> None:
    # Without dropping the BOM, "\ufeff# Tarjetas" is not a heading.
    (tmp_path / "tarjetas.md").write_bytes(codecs.BOM_UTF8 + SAMPLE_MARKDOWN.encode("utf-8"))

    assert _indexed(tmp_path) == SAMPLE_SECTIONS


def test_files_are_ordered_by_name_as_text(tmp_path: Path) -> None:
    # As text, uppercase goes before lowercase. A case-insensitive order
    # (the one Windows uses for its folders) would give a.md first.
    for name in ["a.md", "B.md"]:
        (tmp_path / name).write_text(f"# {name}\n\ntext\n", encoding="utf-8")

    assert [name for name, _ in read_faq_files(tmp_path)] == ["B.md", "a.md"]


def test_data_dir_env_var_selects_another_faq(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "faq").mkdir()
    (tmp_path / "faq" / "horarios.md").write_text("# Horarios\n\nDe 9 a 18.\n", encoding="utf-8")
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(tmp_path))

    assert [name for name, _ in read_faq_files()] == ["horarios.md"]


def test_a_missing_faq_folder_raises_a_clear_error(tmp_path: Path) -> None:
    missing = tmp_path / "faq"

    with pytest.raises(FileNotFoundError, match="not found") as error:
        read_faq_files(missing)
    assert str(missing) in str(error.value)


@pytest.mark.parametrize("other_files", [[], ["notas.txt"]])
def test_a_faq_folder_without_md_files_raises_a_clear_error(
    tmp_path: Path, other_files: list[str]
) -> None:
    for name in other_files:
        (tmp_path / name).write_text("not an FAQ document", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="no .md files") as error:
        read_faq_files(tmp_path)
    assert str(tmp_path) in str(error.value)


# --- Indexed sections ---


def test_the_real_faq_is_indexed_with_source_title_and_text(
    real_sections: list[tuple[str, str, str]],
) -> None:
    # The real_sections fixture already removed NIMBO_DATA_DIR for this test.
    index = _index_faq()

    assert [(s.source, s.title, s.text) for s in index] == real_sections


def test_title_and_text_terms_are_computed_apart(tmp_path: Path) -> None:
    (tmp_path / "horarios.md").write_text("# Horarios\n\nDe 9 a 18.\n", encoding="utf-8")

    [section] = _index_faq(tmp_path)

    assert section.title_terms == {"horari"}
    assert section.text_terms == {"9", "18"}


def test_sections_are_indexed_with_the_same_normalization_as_questions(tmp_path: Path) -> None:
    markdown = "# Tarjetas\n\n## Pérdida o robo\n\nSi perdiste tu tarjeta, bloqueala.\n"
    (tmp_path / "tarjetas.md").write_text(markdown, encoding="utf-8")

    [section] = _index_faq(tmp_path)

    # "Pérdida" in the title and "perdi" in a question give the same term.
    assert terms("perdi") <= section.title_terms
    assert terms("me robaron la tarjeta") <= section.title_terms
    assert terms("cómo bloqueo la tarjeta") <= section.text_terms


def test_indexed_sections_are_immutable(tmp_path: Path) -> None:
    (tmp_path / "horarios.md").write_text("# Horarios\n\nDe 9 a 18.\n", encoding="utf-8")
    [section] = _index_faq(tmp_path)

    with pytest.raises(dataclasses.FrozenInstanceError):
        section.title = "Otro título"  # type: ignore[misc]


# --- Keyword search ---


def _retriever(faq_dir: Path, files: dict[str, str]) -> KeywordRetriever:
    for name, markdown in files.items():
        (faq_dir / name).write_text(markdown, encoding="utf-8")
    return KeywordRetriever(faq_dir)


def _found(results: list[FaqSection]) -> list[tuple[str, int]]:
    return [(result.title, result.score) for result in results]


# Four sections that mention "tarjeta". The best match (term in the title)
# is the last one in file order, so cutting before sorting would miss it.
FOUR_SECTIONS = {
    "a.md": "# Uno\n\nTarjeta.\n",
    "b.md": "# Dos\n\nTarjeta.\n",
    "c.md": "# Tres\n\nTarjeta.\n",
    "d.md": "# Tarjetas\n\nTodo sobre la tarjeta.\n",
}


def test_a_term_in_the_title_weighs_double(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path,
        {
            "a.md": "# Atención\n\nLos horarios cambian en verano.\n",
            "b.md": "# Horarios\n\nDe 9 a 18.\n",
        },
    )

    # b.md comes later in the file order: only the title weight puts it first.
    assert _found(retriever.search("horarios")) == [("Horarios", 2), ("Atención", 1)]


def test_a_term_in_the_title_and_the_text_counts_two_not_three(tmp_path: Path) -> None:
    retriever = _retriever(tmp_path, {"a.md": "# Horarios\n\nLos horarios son de 9 a 18.\n"})

    assert _found(retriever.search("horarios")) == [("Horarios", 2)]


def test_a_repeated_term_counts_once(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path,
        {
            "a.md": "# Avisos\n\nTarjeta, tarjeta, tarjeta y otra tarjeta.\n",
            "b.md": "# Novedades\n\nLa tarjeta tiene un límite nuevo.\n",
        },
    )

    # Two distinct terms beat one term repeated four times.
    assert _found(retriever.search("límite de la tarjeta")) == [("Novedades", 2), ("Avisos", 1)]


def test_ties_keep_the_file_and_position_order(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path,
        {
            "b.md": "# Banco\n\nLa tarjeta llega en 7 días.\n\n## Alfa\n\nOtra tarjeta.\n",
            "a.md": "# Ruta\n\nUna tarjeta.\n",
        },
    )

    # Same score for all three: a.md before b.md and, inside b.md, the file
    # order. The titles are not in alphabetical order (in either direction)
    # on purpose, so breaking ties by title would fail.
    assert _found(retriever.search("tarjeta")) == [("Ruta", 1), ("Banco", 1), ("Banco > Alfa", 1)]


def test_the_default_limit_is_three_best_first(tmp_path: Path) -> None:
    results = _retriever(tmp_path, FOUR_SECTIONS).search("tarjeta")

    assert _found(results) == [("Tarjetas", 2), ("Uno", 1), ("Dos", 1)]


def test_limit_one_gives_only_the_best(tmp_path: Path) -> None:
    results = _retriever(tmp_path, FOUR_SECTIONS).search("tarjeta", limit=1)

    assert _found(results) == [("Tarjetas", 2)]


@pytest.mark.parametrize("limit", [0, -1])
@pytest.mark.parametrize("query", ["tarjeta", "", "¿qué tasa tiene el plazo fijo?"])
def test_a_limit_below_one_raises_a_clear_error(tmp_path: Path, query: str, limit: int) -> None:
    # Also for questions that match nothing: the limit is checked first.
    retriever = _retriever(tmp_path, FOUR_SECTIONS)

    with pytest.raises(ValueError, match="at least 1"):
        retriever.search(query, limit=limit)


@pytest.mark.parametrize(
    "query", ["¿qué tasa tiene el plazo fijo?", "", "¿qué es lo que tengo que hacer?"]
)
def test_no_match_gives_an_empty_list(tmp_path: Path, query: str) -> None:
    assert _retriever(tmp_path, FOUR_SECTIONS).search(query) == []


def test_only_sections_with_a_match_are_returned(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path,
        {"a.md": "# Tarjetas\n\nLímites.\n", "b.md": "# Transferencias\n\nSon inmediatas.\n"},
    )

    assert _found(retriever.search("tarjeta")) == [("Tarjetas", 2)]


def test_the_question_is_normalized_like_the_sections(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path, {"tarjetas.md": "# Tarjetas\n\n## Pérdida o robo\n\nBloqueala desde la app.\n"}
    )

    [result] = retriever.search("PERDI")

    assert result.title == "Tarjetas > Pérdida o robo"


def test_results_carry_source_title_text_and_score(tmp_path: Path) -> None:
    retriever = _retriever(
        tmp_path,
        {"tarjetas.md": "# Tarjetas\n\n## Pérdida o robo\n\nLlamá al 0800 de 8 a 20 hs.\n"},
    )

    # "robaron" and "tarjeta" are both in the title: 2 + 2.
    assert retriever.search("me robaron la tarjeta") == [
        FaqSection(
            source="tarjetas.md",
            title="Tarjetas > Pérdida o robo",
            text="Llamá al 0800 de 8 a 20 hs.",
            score=4,
        )
    ]


def test_results_are_immutable(tmp_path: Path) -> None:
    [result] = _retriever(tmp_path, {"a.md": "# Tarjetas\n\nLímites.\n"}).search("tarjeta")

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.score = 99  # type: ignore[misc]


def test_the_faq_is_read_once_when_the_retriever_is_created(tmp_path: Path) -> None:
    retriever = _retriever(tmp_path, {"a.md": "# Tarjetas\n\nLímites.\n"})
    (tmp_path / "a.md").unlink()

    # Searching does not read the folder again.
    assert _found(retriever.search("tarjeta")) == [("Tarjetas", 2)]


def test_the_default_retriever_searches_the_real_faq(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)

    first = KeywordRetriever().search("me robaron la tarjeta")[0]

    assert (first.source, first.title) == ("tarjetas.md", "Tarjetas > Pérdida o robo")
    assert "de 8 a 20 hs" in first.text


# --- Paraphrased questions on the real FAQ ---

ATTENTION = "Atención al cliente"
SECURITY = "Seguridad"
CARDS = "Tarjetas"
LOST_OR_STOLEN = "Tarjetas > Pérdida o robo"
TRANSFERS = "Transferencias"


@pytest.fixture
def real_retriever(monkeypatch: pytest.MonkeyPatch) -> KeywordRetriever:
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    return KeywordRetriever()


def _titles(results: list[FaqSection]) -> list[str]:
    return [result.title for result in results]


@pytest.mark.parametrize(
    ("question", "expected_first"),
    [
        ("me robaron la tarjeta", LOST_OR_STOLEN),
        ("perdí mi tarjeta, ¿qué hago?", LOST_OR_STOLEN),
        ("¿cómo bloqueo la tarjeta?", LOST_OR_STOLEN),
        ("¿cuánto sale el mantenimiento de la Oro?", CARDS),
        ("¿cuál es el límite de la clásica?", CARDS),
        ("¿cuánto puedo transferir por día?", TRANSFERS),
        ("¿horario de las sucursales?", ATTENTION),
        ("me pidieron la clave por WhatsApp", SECURITY),
        pytest.param(
            "¿me pueden pedir el CVV?",
            SECURITY,
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    '"CVV" is not in the FAQ, which says "código de seguridad"; no general '
                    "rule joins them, so the LLM is expected to rephrase the search"
                ),
            ),
        ),
    ],
)
def test_paraphrased_question_finds_the_obvious_section_first(
    real_retriever: KeywordRetriever, question: str, expected_first: str
) -> None:
    results = real_retriever.search(question)

    assert results
    assert results[0].title == expected_first


@pytest.mark.parametrize(
    ("question", "expected_in_top_two"),
    [
        # The 0800 schedule differs between these two sections: both must come up.
        ("¿a qué hora atiende el 0800?", [ATTENTION, LOST_OR_STOLEN]),
        ("quiero hacer un reclamo", [ATTENTION]),
        ("mandé plata y no llegó", [TRANSFERS]),
    ],
)
def test_ambiguous_question_finds_the_section_in_the_top_two(
    real_retriever: KeywordRetriever, question: str, expected_in_top_two: list[str]
) -> None:
    top_two = _titles(real_retriever.search(question))[:2]

    for title in expected_in_top_two:
        assert title in top_two


@pytest.mark.parametrize(
    "question",
    [
        "¿qué tasa tiene el plazo fijo?",
        pytest.param(
            "¿cómo pido un préstamo?",
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    '"pedir" is a generic verb, and with a score threshold above 0 one shared '
                    'word returns "Seguridad" ("te los pide"); the agent must drop sections '
                    "that do not address the question (pending item (f), add-assistant-agent)"
                ),
            ),
        ),
        "hola",
    ],
)
def test_question_outside_the_faq_finds_nothing(
    real_retriever: KeywordRetriever, question: str
) -> None:
    assert real_retriever.search(question) == []
