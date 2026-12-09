"""Tests for the metrics record of every turn, through handle_message. Fake LLM: no API, no key."""

import datetime
import logging
import re

import anthropic
import httpx2
import pytest
from fakes import FakeLLM, FakeRetriever, text_response, tool_use_response

from nimbo.agent import ERROR_MESSAGE, TICKET_NOTICE, Assistant, handle_message
from nimbo.clients import Client, load_clients
from nimbo.session import Session
from nimbo.tickets import connect

DAY = datetime.date(2026, 12, 9)
LUCIA_PHONE = "+5491155550001"
CARD = "4111 1111 1111 1111"  # passes Luhn
ESCALATE = ("escalate_to_human", {"reason": "Quiere reclamar un cobro.", "category": "reclamo"})


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _assistant(llm: FakeLLM, clients: list[Client]) -> Assistant:
    retriever = FakeRetriever([("tarjetas.md", "Pérdida o robo", "Bloqueala desde la app.")])
    return Assistant(
        llm=llm, retriever=retriever, clients=clients, db=connect(":memory:"), today=lambda: DAY
    )


def _lucia(clients: list[Client]) -> Session:
    return Session(client=next(c for c in clients if c.id == "c-001"))


def _turns(assistant: Assistant) -> list[tuple]:
    return assistant.db.execute(
        "SELECT day, conversation_id, identified, kind, outcome FROM turns ORDER BY id"
    ).fetchall()


def _events(assistant: Assistant) -> list[tuple]:
    return assistant.db.execute("SELECT kind, value, label FROM turn_events ORDER BY id").fetchall()


def _server_error() -> anthropic.APIError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(500, request=request)
    return anthropic.InternalServerError("server error", response=response, body=None)


# --- One row per message turn ---------------------------------------------------


def test_a_greeting(clients):
    assistant = _assistant(FakeLLM([text_response("¡Hola! ¿En qué te ayudo?")]), clients)
    session = Session()

    handle_message(assistant, session, "hola")

    assert _turns(assistant) == [("2026-12-09", session.conversation_id, 0, "mensaje", "sin_tools")]
    assert _events(assistant) == []


def test_a_balance_question(clients):
    llm = FakeLLM([tool_use_response(("get_balance", {})), text_response("Tenés $254.300,50.")])
    assistant = _assistant(llm, clients)
    session = _lucia(clients)

    handle_message(assistant, session, "¿cuál es mi saldo?")

    assert _turns(assistant) == [("2026-12-09", session.conversation_id, 1, "mensaje", "con_datos")]
    assert _events(assistant) == [("tool", "get_balance", "ok")]


def test_a_question_the_faq_does_not_answer(clients):
    llm = FakeLLM(
        [
            tool_use_response(("search_faq", {"query": "préstamo hipotecario"})),
            text_response("No tengo esa información."),
        ]
    )
    assistant = _assistant(llm, clients)

    handle_message(assistant, Session(), "¿cómo pido un préstamo?")

    assert [turn[4] for turn in _turns(assistant)] == ["sin_informacion"]
    assert _events(assistant) == [("tool", "search_faq", "sin_resultados")]


def test_a_faq_answer_keeps_the_section(clients):
    llm = FakeLLM(
        [
            tool_use_response(("search_faq", {"query": "robo de tarjeta"})),
            text_response("Bloqueala desde la app."),
        ]
    )
    assistant = _assistant(llm, clients)

    handle_message(assistant, Session(), "me robaron la tarjeta")

    assert [turn[4] for turn in _turns(assistant)] == ["con_datos"]
    assert _events(assistant) == [
        ("tool", "search_faq", "ok"),
        ("faq_section", "tarjetas.md > Pérdida o robo", None),
    ]


def test_an_escalation(clients):
    llm = FakeLLM([tool_use_response(ESCALATE), text_response("Te derivé.")])
    assistant = _assistant(llm, clients)

    handle_message(assistant, Session(), "quiero hacer un reclamo")

    assert [turn[4] for turn in _turns(assistant)] == ["derivado"]
    assert _events(assistant) == [
        ("tool", "escalate_to_human", "ticket_nuevo"),
        ("ticket_category", "reclamo", None),
    ]


@pytest.mark.parametrize("failure", [_server_error(), RuntimeError("boom")])
def test_a_failure_in_the_first_round_is_an_error_without_events(clients, failure):
    # Before any tool: no tool event, and still a row, so failures are counted.
    assistant = _assistant(FakeLLM([failure]), clients)
    session = Session()

    reply = handle_message(assistant, session, "hola")

    assert reply.text == ERROR_MESSAGE
    assert _turns(assistant) == [("2026-12-09", session.conversation_id, 0, "mensaje", "error")]
    assert _events(assistant) == []


def test_a_turn_that_fails_after_a_ticket_is_an_error_and_keeps_its_tools(clients):
    llm = FakeLLM([tool_use_response(ESCALATE), _server_error()])
    assistant = _assistant(llm, clients)

    reply = handle_message(assistant, Session(), "quiero hacer un reclamo")

    assert reply.text == ERROR_MESSAGE
    assert [turn[4] for turn in _turns(assistant)] == ["error"]
    assert _events(assistant) == [
        ("tool", "escalate_to_human", "ticket_nuevo"),
        ("ticket_category", "reclamo", None),
    ]


def test_tools_that_all_failed_are_an_error(clients):
    llm = FakeLLM(
        [
            tool_use_response(("get_movements", {"limit": "muchos"})),
            text_response("No pude traer tus movimientos."),
        ]
    )
    assistant = _assistant(llm, clients)

    handle_message(assistant, _lucia(clients), "mis movimientos")

    assert [turn[4] for turn in _turns(assistant)] == ["error"]
    assert _events(assistant) == [("tool", "get_movements", "error")]


def test_a_message_with_a_card_keeps_only_the_kind(clients):
    assistant = _assistant(FakeLLM([text_response("Nunca compartas tu tarjeta.")]), clients)

    handle_message(assistant, Session(), f"mi tarjeta es {CARD}")

    assert [turn[4] for turn in _turns(assistant)] == ["sin_tools"]
    assert _events(assistant) == [("sensitive", "tarjeta", None)]


def test_an_invented_tool_is_stored_as_unknown(clients):
    llm = FakeLLM(
        [tool_use_response(("transfer_money", {"amount": 1000})), text_response("No puedo.")]
    )
    assistant = _assistant(llm, clients)

    handle_message(assistant, Session(), "transferí mil pesos")

    assert _events(assistant) == [("tool", "desconocida", "error")]


# --- Commands and the conversation id -------------------------------------------------


def test_commands_go_to_the_conversation_where_they_were_typed(clients):
    llm = FakeLLM([text_response("Hola."), text_response("Hola, Lucía.")])
    assistant = _assistant(llm, clients)
    session = Session()
    anonymous = session.conversation_id

    handle_message(assistant, session, "hola")
    handle_message(assistant, session, "/login +5491100000000")
    assert session.conversation_id == anonymous  # a failed /login keeps it
    handle_message(assistant, session, f"/login {LUCIA_PHONE}")
    lucia = session.conversation_id
    handle_message(assistant, session, "/ayuda")
    handle_message(assistant, session, "hola de nuevo")
    handle_message(assistant, session, "/logout")
    after_logout = session.conversation_id

    assert len({anonymous, lucia, after_logout}) == 3
    assert _turns(assistant) == [
        ("2026-12-09", anonymous, 0, "mensaje", "sin_tools"),
        ("2026-12-09", anonymous, 0, "comando", "login_fallido"),
        ("2026-12-09", anonymous, 0, "comando", "login_ok"),
        ("2026-12-09", lucia, 1, "comando", "desconocido"),
        ("2026-12-09", lucia, 1, "mensaje", "sin_tools"),
        ("2026-12-09", lucia, 1, "comando", "logout"),
    ]
    assert _events(assistant) == []


def test_a_logout_without_a_session_also_renews_the_id(clients):
    assistant = _assistant(FakeLLM([]), clients)
    session = Session()
    before = session.conversation_id

    handle_message(assistant, session, "/logout")

    assert session.conversation_id != before
    assert _turns(assistant) == [("2026-12-09", before, 0, "comando", "logout")]


def test_the_conversation_id_is_random_and_not_derived_from_the_client(clients):
    ids = {Session().conversation_id for _ in range(50)}

    assert len(ids) == 50
    assert all(re.fullmatch(r"[0-9a-f]{16}", conversation_id) for conversation_id in ids)
    # Two logins as the same client give two different ids.
    first, second = _lucia(clients), _lucia(clients)
    assistant = _assistant(FakeLLM([]), clients)
    handle_message(assistant, first, f"/login {LUCIA_PHONE}")
    handle_message(assistant, second, f"/login {LUCIA_PHONE}")
    assert first.conversation_id != second.conversation_id


def test_the_tools_of_a_turn_do_not_leak_into_the_next_one(clients):
    llm = FakeLLM(
        [
            tool_use_response(("get_balance", {})),
            text_response("Tenés $254.300,50."),
            text_response("De nada."),
        ]
    )
    assistant = _assistant(llm, clients)
    session = _lucia(clients)

    handle_message(assistant, session, "¿cuál es mi saldo?")
    handle_message(assistant, session, "gracias")

    assert [turn[4] for turn in _turns(assistant)] == ["con_datos", "sin_tools"]
    assert len(_events(assistant)) == 1


# --- A metrics failure never changes the reply -----------------------------------


def test_a_database_error_keeps_the_reply_and_logs_only_its_type(clients, caplog):
    llm = FakeLLM([tool_use_response(ESCALATE), text_response("Te derivé, Calle Falsa 123.")])
    assistant = _assistant(llm, clients)
    assistant.db.execute("DROP TABLE turns")

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        reply = handle_message(assistant, Session(), f"reclamo, mi tarjeta es {CARD}")

    assert reply.text == "Te derivé, Calle Falsa 123."
    assert len(reply.warnings) == 1
    assert len(reply.ticket_notices) == 1
    assert reply.ticket_notices[0].startswith(TICKET_NOTICE.split("{")[0])
    assert "OperationalError" in caplog.text
    assert "Calle Falsa" not in caplog.text
    assert "reclamo" not in caplog.text
    assert "4111" not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_a_failure_halfway_keeps_nothing_of_the_turn(clients):
    # The turn is inserted, its events fail: the whole turn is rolled back.
    assistant = _assistant(FakeLLM([text_response("Nunca compartas tu tarjeta.")]), clients)
    assistant.db.execute("DROP TABLE turn_events")

    reply = handle_message(assistant, Session(), f"mi tarjeta es {CARD}")

    assert reply.text == "Nunca compartas tu tarjeta."
    assert _turns(assistant) == []


def test_a_command_with_a_database_error_still_answers(clients):
    assistant = _assistant(FakeLLM([]), clients)
    assistant.db.execute("DROP TABLE turns")

    reply = handle_message(assistant, Session(), f"/login {LUCIA_PHONE}")

    assert reply.text.startswith("Listo, Lucía Ferreyra.")


# --- Never any text -----------------------------------------------------------------

CANARY = "CANARIO7Q"


def test_the_canary_reaches_no_column_of_the_metrics(clients):
    llm = FakeLLM(
        [
            tool_use_response(
                ("search_faq", {"query": f"robo {CANARY}"}),
                ("escalate_to_human", {"reason": f"Reclamo {CANARY}", "category": "reclamo"}),
                ("escalate_to_human", {"reason": "Otro", "category": CANARY}),
                (f"tool_{CANARY}", {"x": CANARY}),
            ),
            text_response(f"Listo {CANARY}."),
            text_response(f"Hola {CANARY}."),
        ]
    )
    assistant = _assistant(llm, clients)
    session = Session()

    handle_message(assistant, session, f"/login +54{CANARY}")
    handle_message(assistant, session, f"quiero reclamar {CANARY}, clave {CANARY}")
    handle_message(assistant, session, f"{CANARY}")

    # The turns were recorded (so the check below is not vacuous)...
    assert [turn[3:] for turn in _turns(assistant)] == [
        ("comando", "login_fallido"),
        ("mensaje", "derivado"),
        ("mensaje", "sin_tools"),
    ]
    assert ("tool", "desconocida", "error") in _events(assistant)
    # ...and no column of any metrics table has the canary.
    for table in ("turns", "turn_events"):
        for row in assistant.db.execute(f"SELECT * FROM {table}"):
            assert all(CANARY not in str(value) for value in row), (table, row)
