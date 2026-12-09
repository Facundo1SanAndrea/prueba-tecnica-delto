"""Tests for the conversation metrics: tables, tool labels and turn outcome. No API, no key."""

import datetime

import pytest
from fakes import FakeRetriever

from nimbo.clients import Client, load_clients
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
    OUTCOME_ERROR,
    OUTCOME_ESCALATED,
    OUTCOME_NO_INFORMATION,
    OUTCOME_NO_TOOLS,
    OUTCOME_WITH_DATA,
    ToolUse,
    classify_turn,
    record_turn,
)
from nimbo.sensitive import SensitiveKind
from nimbo.session import Session
from nimbo.tickets import CATEGORY_COMPLAINT, CATEGORY_UNRECOGNIZED_MOVEMENT, connect
from nimbo.tools import (
    ESCALATE_TO_HUMAN,
    GET_BALANCE,
    GET_MOVEMENTS,
    REPORT_UNRECOGNIZED_MOVEMENT,
    SEARCH_FAQ,
    run_tool,
)

DAY = datetime.date(2026, 12, 9)
FAQ_SECTIONS = [
    ("tarjetas.md", "Pérdida o robo", "Bloqueala desde la app o llamá al 0800."),
    ("transferencias.md", "Transferencias", "Las transferencias son inmediatas."),
]

BALANCE_OK = ToolUse(GET_BALANCE, LABEL_OK)
MOVEMENTS_ERROR = ToolUse(GET_MOVEMENTS, LABEL_ERROR)
MOVEMENTS_OK = ToolUse(GET_MOVEMENTS, LABEL_OK)
FAQ_OK = ToolUse(SEARCH_FAQ, LABEL_OK, (EVENT_FAQ_SECTION, "tarjetas.md > Pérdida o robo"))
FAQ_EMPTY = ToolUse(SEARCH_FAQ, LABEL_NO_RESULTS)
ESCALATED = ToolUse(ESCALATE_TO_HUMAN, LABEL_NEW_TICKET, (EVENT_TICKET_CATEGORY, "reclamo"))
ESCALATED_AGAIN = ToolUse(
    ESCALATE_TO_HUMAN, LABEL_EXISTING_TICKET, (EVENT_TICKET_CATEGORY, "reclamo")
)


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _session(clients: list[Client], client_id: str | None = None) -> Session:
    if client_id is None:
        return Session()
    return Session(client=next(c for c in clients if c.id == client_id))


def _run(name, tool_input, session, db=None):
    retriever = FakeRetriever(FAQ_SECTIONS)
    outcome = run_tool(name, tool_input, session, retriever, db or connect(":memory:"))
    return outcome.metric_label, outcome.topic


# --- classify_turn ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("failed", "tools", "expected"),
    [
        (False, [], OUTCOME_NO_TOOLS),
        (False, [BALANCE_OK], OUTCOME_WITH_DATA),
        (False, [FAQ_OK], OUTCOME_WITH_DATA),
        (False, [FAQ_EMPTY], OUTCOME_NO_INFORMATION),
        (False, [ESCALATED], OUTCOME_ESCALATED),
        (False, [ESCALATED_AGAIN], OUTCOME_ESCALATED),
        (True, [], OUTCOME_ERROR),
    ],
    ids=["sin tools", "saldo", "faq", "faq vacío", "derivación", "derivación repetida", "falla"],
)
def test_each_outcome(failed, tools, expected):
    assert classify_turn(failed, tools) == expected


@pytest.mark.parametrize(
    ("failed", "tools", "expected"),
    [
        # The client got the error message: nothing done before counts more.
        (True, [ESCALATED], OUTCOME_ERROR),
        (True, [BALANCE_OK], OUTCOME_ERROR),
        (False, [FAQ_OK, ESCALATED], OUTCOME_ESCALATED),
        (False, [FAQ_EMPTY, BALANCE_OK], OUTCOME_WITH_DATA),
        (False, [BALANCE_OK, FAQ_EMPTY], OUTCOME_WITH_DATA),
    ],
    ids=[
        "falla y derivación",
        "falla y saldo",
        "faq y derivación",
        "vacío y saldo",
        "saldo y vacío",
    ],
)
def test_the_first_outcome_that_applies_wins(failed, tools, expected):
    assert classify_turn(failed, tools) == expected


def test_tools_that_all_failed_are_an_error_never_no_tools():
    assert classify_turn(False, [MOVEMENTS_ERROR]) == OUTCOME_ERROR
    assert classify_turn(False, [MOVEMENTS_ERROR, MOVEMENTS_ERROR]) == OUTCOME_ERROR


def test_an_error_and_then_the_tool_right_is_with_data():
    assert classify_turn(False, [MOVEMENTS_ERROR, MOVEMENTS_OK]) == OUTCOME_WITH_DATA


def test_an_error_and_an_escalation_is_escalated():
    assert classify_turn(False, [MOVEMENTS_ERROR, ESCALATED]) == OUTCOME_ESCALATED


def test_an_error_and_an_empty_faq_is_no_information():
    assert classify_turn(False, [MOVEMENTS_ERROR, FAQ_EMPTY]) == OUTCOME_NO_INFORMATION


# --- Label and topic of each tool --------------------------------------------------


def test_balance(clients):
    assert _run(GET_BALANCE, {}, _session(clients, "c-001")) == (LABEL_OK, None)


def test_movements(clients):
    assert _run(GET_MOVEMENTS, {}, _session(clients, "c-001")) == (LABEL_OK, None)


def test_movements_of_a_client_without_movements_are_still_data(clients):
    # Ana Paz has none: "you have no movements" is an answer with data.
    assert _run(GET_MOVEMENTS, {}, _session(clients, "c-003")) == (LABEL_OK, None)


def test_movements_with_a_bad_limit(clients):
    assert _run(GET_MOVEMENTS, {"limit": "muchos"}, _session(clients, "c-001")) == (
        LABEL_ERROR,
        None,
    )


def test_faq_with_sections_keeps_only_the_best_one(clients):
    label, topic = _run(SEARCH_FAQ, {"query": "robo de la tarjeta"}, _session(clients))

    assert (label, topic) == (LABEL_OK, (EVENT_FAQ_SECTION, "tarjetas.md > Pérdida o robo"))


def test_faq_without_sections(clients):
    assert _run(SEARCH_FAQ, {"query": "préstamo hipotecario"}, _session(clients)) == (
        LABEL_NO_RESULTS,
        None,
    )


def test_faq_with_a_bad_query(clients):
    assert _run(SEARCH_FAQ, {"query": 42}, _session(clients)) == (LABEL_ERROR, None)


def test_escalation_new_and_repeated(clients):
    db = connect(":memory:")
    session = _session(clients)
    tool_input = {"reason": "Quiere reclamar.", "category": CATEGORY_COMPLAINT}

    first = _run(ESCALATE_TO_HUMAN, tool_input, session, db)
    second = _run(ESCALATE_TO_HUMAN, tool_input, session, db)

    assert first == (LABEL_NEW_TICKET, (EVENT_TICKET_CATEGORY, CATEGORY_COMPLAINT))
    assert second == (LABEL_EXISTING_TICKET, (EVENT_TICKET_CATEGORY, CATEGORY_COMPLAINT))


def test_escalation_with_a_category_that_does_not_exist(clients):
    # The category the LLM wrote is not kept: only one already validated is.
    tool_input = {"reason": "Quiere reclamar.", "category": "inventada"}

    assert _run(ESCALATE_TO_HUMAN, tool_input, _session(clients)) == (LABEL_ERROR, None)


def test_report_new_and_repeated(clients):
    db = connect(":memory:")
    session = _session(clients, "c-001")
    topic = (EVENT_TICKET_CATEGORY, CATEGORY_UNRECOGNIZED_MOVEMENT)

    first = _run(REPORT_UNRECOGNIZED_MOVEMENT, {"movement_id": "mov-c61357"}, session, db)
    second = _run(REPORT_UNRECOGNIZED_MOVEMENT, {"movement_id": "mov-c61357"}, session, db)

    assert first == (LABEL_NEW_TICKET, topic)
    assert second == (LABEL_EXISTING_TICKET, topic)


def test_report_of_a_movement_that_is_not_there(clients):
    session = _session(clients, "c-001")

    assert _run(REPORT_UNRECOGNIZED_MOVEMENT, {"movement_id": "mov-000000"}, session) == (
        LABEL_ERROR,
        None,
    )


def test_a_tool_not_offered(clients):
    # Without a client, the account tools are not offered.
    assert _run(GET_BALANCE, {}, _session(clients)) == (LABEL_ERROR, None)


# --- Tables and record_turn ----------------------------------------------------------


def test_every_connection_has_the_metrics_tables():
    db = connect(":memory:")

    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    assert {"tickets", "turns", "turn_events"} <= tables


def test_record_turn_stores_the_exact_rows():
    db = connect(":memory:")

    turn_id = record_turn(
        db,
        day=DAY,
        conversation_id="a1b2c3d4e5f60718",
        identified=True,
        kind=KIND_MESSAGE,
        outcome=OUTCOME_ESCALATED,
        tools=[FAQ_OK, MOVEMENTS_ERROR, ESCALATED],
        # Given out of order: stored always as tarjeta, clave, codigo.
        sensitive=[SensitiveKind.CODE, SensitiveKind.CARD],
    )

    assert db.execute("SELECT * FROM turns").fetchall() == [
        (turn_id, "2026-12-09", "a1b2c3d4e5f60718", 1, "mensaje", "derivado")
    ]
    assert db.execute(
        "SELECT turn_id, kind, value, label FROM turn_events ORDER BY id"
    ).fetchall() == [
        (turn_id, "tool", "search_faq", "ok"),
        (turn_id, "faq_section", "tarjetas.md > Pérdida o robo", None),
        (turn_id, "tool", "get_movements", "error"),
        (turn_id, "tool", "escalate_to_human", "ticket_nuevo"),
        (turn_id, "ticket_category", "reclamo", None),
        (turn_id, "sensitive", "tarjeta", None),
        (turn_id, "sensitive", "codigo", None),
    ]


def test_record_turn_without_events():
    db = connect(":memory:")

    record_turn(
        db,
        day=DAY,
        conversation_id="0011223344556677",
        identified=False,
        kind=KIND_COMMAND,
        outcome="login_fallido",
    )

    assert db.execute("SELECT day, identified, kind, outcome FROM turns").fetchall() == [
        ("2026-12-09", 0, "comando", "login_fallido")
    ]
    assert db.execute("SELECT COUNT(*) FROM turn_events").fetchone() == (0,)


def test_record_turn_is_committed(tmp_path):
    # Another connection sees it: nimbo-stats reads with its own connection.
    path = tmp_path / "nimbo.db"
    record_turn(
        connect(path),
        day=DAY,
        conversation_id="0011223344556677",
        identified=False,
        kind=KIND_MESSAGE,
        outcome=OUTCOME_NO_TOOLS,
    )

    assert connect(path).execute("SELECT outcome FROM turns").fetchall() == [("sin_tools",)]
