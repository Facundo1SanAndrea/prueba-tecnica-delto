"""Tests for nimbo-stats: queries, the exact report text and read-only access. No API, no key."""

import datetime
import sqlite3

import pytest

from nimbo.metrics import (
    EVENT_FAQ_SECTION,
    EVENT_TICKET_CATEGORY,
    KIND_COMMAND,
    KIND_MESSAGE,
    LABEL_ERROR,
    LABEL_EXISTING_TICKET,
    LABEL_NEW_TICKET,
    LABEL_NO_RESULTS,
    LABEL_OK,
    ToolUse,
    record_turn,
)
from nimbo.sensitive import SensitiveKind
from nimbo.stats import NO_DATA, collect, format_stats, main, percent, report
from nimbo.tickets import connect

DAY = datetime.date(2026, 12, 9)


def _message(db, conversation, outcome, tools=(), sensitive=(), identified=False):
    record_turn(
        db,
        day=DAY,
        conversation_id=conversation,
        identified=identified,
        kind=KIND_MESSAGE,
        outcome=outcome,
        tools=tools,
        sensitive=sensitive,
    )


def _command(db, conversation, outcome, identified=False):
    record_turn(
        db,
        day=DAY,
        conversation_id=conversation,
        identified=identified,
        kind=KIND_COMMAND,
        outcome=outcome,
    )


def _sample(db: sqlite3.Connection) -> None:
    """Three conversations: 7 message turns (3 identified) and 4 commands."""
    # A: anonymous greeting, then a failed and a good /login.
    _message(db, "a", "sin_tools")
    _command(db, "a", "login_fallido")
    _command(db, "a", "login_ok")
    # B: Lucía, identified: balance, an escalation with a card, a failed tool, /logout.
    _message(db, "b", "con_datos", [ToolUse("get_balance", LABEL_OK)], identified=True)
    _message(
        db,
        "b",
        "derivado",
        [ToolUse("escalate_to_human", LABEL_NEW_TICKET, (EVENT_TICKET_CATEGORY, "reclamo"))],
        [SensitiveKind.CARD],
        identified=True,
    )
    _message(db, "b", "error", [ToolUse("get_movements", LABEL_ERROR)], identified=True)
    _command(db, "b", "logout", identified=True)
    # C: anonymous FAQ, empty and then found, a failure with a password, /ayuda.
    _message(db, "c", "sin_informacion", [ToolUse("search_faq", LABEL_NO_RESULTS)])
    _message(
        db,
        "c",
        "con_datos",
        [ToolUse("search_faq", LABEL_OK, (EVENT_FAQ_SECTION, "tarjetas.md > Pérdida o robo"))],
    )
    _message(db, "c", "error", sensitive=[SensitiveKind.PASSWORD])
    _command(db, "c", "desconocido")


EXPECTED = "\n".join(
    [
        "Banco Nimbo - medición de conversaciones",
        "Conversaciones: 3   Turnos: 7   Con cliente identificado: 3 (42,9 %)",
        "",
        "Si pudo ayudar (turnos)",
        "  con datos               2   28,6 %",
        "  derivado                1   14,3 %",
        "  sin información         1   14,3 %",
        "  respuesta sin consulta  1   14,3 %",
        "  error                   2   28,6 %",
        "Conversaciones con al menos una derivación: 1 de 3 (33,3 %)",
        "",
        "Por qué escriben (tools usadas)",
        "  search_faq         2",
        "  escalate_to_human  1",
        "  get_balance        1",
        "  get_movements      1",
        "",
        "Secciones del FAQ más consultadas (hasta 5)",
        "  tarjetas.md > Pérdida o robo  1",
        "",
        "Tickets por categoría (turnos que derivaron o reportaron)",
        "  reclamo  1",
        "",
        "Datos sensibles detectados",
        "  tarjeta  1",
        "  clave    1",
        "  código   0",
        "",
        "Comandos (fuera de los porcentajes)",
        "  login_ok       1",
        "  login_fallido  1",
        "  logout         1",
        "  desconocido    1",
    ]
)


# --- The report text ---------------------------------------------------------------


def test_the_exact_report():
    db = connect(":memory:")
    _sample(db)

    assert format_stats(collect(db)) == EXPECTED


def test_commands_are_left_out_of_the_percentages_and_of_the_conversations():
    db = connect(":memory:")
    _message(db, "a", "con_datos", [ToolUse("get_balance", LABEL_OK)])
    for _ in range(5):
        _command(db, "a", "login_fallido")
    _command(db, "solo-comandos", "logout")

    stats = collect(db)

    assert (stats.conversations, stats.message_turns) == (1, 1)
    assert ("con_datos", 1) in stats.outcomes
    assert "  con datos               1  100,0 %" in format_stats(stats)


def test_empty_blocks_say_none():
    db = connect(":memory:")
    _message(db, "a", "sin_tools")

    text = format_stats(collect(db))

    assert "Por qué escriben (tools usadas)\n  (ninguno)\n" in text
    assert "(hasta 5)\n  (ninguno)\n" in text
    assert "(turnos que derivaron o reportaron)\n  (ninguno)\n" in text


def test_a_conversation_counts_as_escalated_with_a_reused_ticket_or_a_failed_turn():
    db = connect(":memory:")
    ticket_again = ToolUse("escalate_to_human", LABEL_EXISTING_TICKET)
    ticket_then_failure = ToolUse("report_unrecognized_movement", LABEL_NEW_TICKET)
    _message(db, "a", "derivado", [ticket_again])
    _message(db, "a", "derivado", [ticket_again])  # same conversation: counted once
    _message(db, "b", "error", [ticket_then_failure])  # the API failed after the ticket
    _message(db, "c", "error", [ToolUse("get_movements", LABEL_ERROR)])

    assert collect(db).escalated_conversations == 2


def test_only_the_five_most_consulted_faq_sections():
    db = connect(":memory:")
    for number, times in enumerate([1, 6, 2, 5, 3, 4]):
        section = ToolUse("search_faq", LABEL_OK, (EVENT_FAQ_SECTION, f"faq.md > S{number}"))
        for _ in range(times):
            _message(db, "a", "con_datos", [section])

    assert collect(db).faq_sections == [
        ("faq.md > S1", 6),
        ("faq.md > S3", 5),
        ("faq.md > S5", 4),
        ("faq.md > S4", 3),
        ("faq.md > S2", 2),
    ]


@pytest.mark.parametrize(
    ("part", "total", "expected"),
    [(31, 58, "53,4 %"), (1, 3, "33,3 %"), (2, 3, "66,7 %"), (1, 1, "100,0 %"), (0, 0, "0,0 %")],
)
def test_percent_is_argentine_style(part, total, expected):
    assert percent(part, total) == expected


# --- Read only, never creates the database ----------------------------------------------


def test_a_missing_database_says_no_data_and_is_not_created(tmp_path):
    path = tmp_path / "nimbo.db"

    assert report(path) == NO_DATA
    assert not path.exists()


def test_a_database_without_the_metrics_tables_says_no_data_and_is_not_changed(tmp_path):
    path = tmp_path / "nimbo.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE tickets (id INTEGER PRIMARY KEY)")
    old.commit()
    old.close()
    before = path.read_bytes()

    assert report(path) == NO_DATA
    assert path.read_bytes() == before


def test_a_database_without_turns_says_no_data(tmp_path):
    path = tmp_path / "nimbo.db"
    connect(path).close()

    assert report(path) == NO_DATA


def test_the_report_does_not_change_the_database(tmp_path):
    path = tmp_path / "nimbo.db"
    db = connect(path)
    _sample(db)
    db.close()
    before = path.read_bytes()

    assert report(path) == EXPECTED
    assert path.read_bytes() == before


def test_main_reads_the_database_of_nimbo_db_path(tmp_path, monkeypatch, capsys):
    path = tmp_path / "otra.db"
    db = connect(path)
    _sample(db)
    db.close()
    monkeypatch.setenv("NIMBO_DB_PATH", str(path))

    main()

    assert capsys.readouterr().out == EXPECTED + "\n"
