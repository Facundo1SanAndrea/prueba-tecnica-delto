"""Tests for the conversation kept in each ticket (add-conversation-summary). No API, no key."""

import anthropic
import httpx2
import pytest
from fakes import FakeLLM, FakeRetriever, text_response, tool_use_response

from nimbo.agent import ERROR_MESSAGE, Assistant, handle_message
from nimbo.clients import Client, load_clients
from nimbo.sensitive import CARD_MASK, PASSWORD_MASK
from nimbo.session import (
    MAX_TRANSCRIPT_TURNS,
    OMITTED_MARK,
    Session,
    conversation_text,
)
from nimbo.tickets import CATEGORY_COMPLAINT, PRIORITY_NORMAL, add_reason, connect, create_ticket
from nimbo.tools import open_ticket

CARD = "4111 1111 1111 1111"  # passes Luhn
ESCALATE = ("escalate_to_human", {"reason": "Pide hablar con una persona.", "category": "reclamo"})
REPORT_ABROAD = ("report_unrecognized_movement", {"movement_id": "mov-49134d"})


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _assistant(llm: FakeLLM, clients: list[Client]) -> Assistant:
    retriever = FakeRetriever([("tarjetas.md", "Pérdida o robo", "Bloqueala.")])
    return Assistant(llm=llm, retriever=retriever, clients=clients, db=connect(":memory:"))


def _conversations(assistant: Assistant) -> list[str | None]:
    return [row[0] for row in assistant.db.execute("SELECT conversation FROM tickets ORDER BY id")]


def _turn(user: str, assistant: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


def _server_error() -> anthropic.APIError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(500, request=request)
    return anthropic.InternalServerError("server error", response=response, body=None)


# --- conversation_text: format and limit ------------------------------------


def test_format_is_one_message_per_paragraph_with_who_said_it():
    history = _turn("hola", "¡Hola! ¿En qué te ayudo?")

    text = conversation_text(history, "quiero hablar con una persona")

    assert text == (
        "Cliente: hola\n\n"
        "Asistente: ¡Hola! ¿En qué te ayudo?\n\n"
        "Cliente: quiero hablar con una persona"
    )


def test_only_the_current_message():
    assert conversation_text([], "no reconozco un gasto") == "Cliente: no reconozco un gasto"


def test_only_the_history():
    assert conversation_text(_turn("hola", "Hola."), None) == "Cliente: hola\n\nAsistente: Hola."


def test_nothing_to_keep_gives_none():
    assert conversation_text([], None) is None


def test_a_message_with_line_breaks_is_kept_whole():
    text = conversation_text([], "primera línea\nsegunda línea")

    assert text == "Cliente: primera línea\nsegunda línea"


def test_ten_turns_go_in_whole_without_the_mark():
    history = [message for n in range(10) for message in _turn(f"pregunta {n}", f"respuesta {n}")]

    text = conversation_text(history, "la actual")

    assert MAX_TRANSCRIPT_TURNS == 10
    assert not text.startswith("[")
    assert text.startswith("Cliente: pregunta 0\n\n")
    assert text.endswith("\n\nCliente: la actual")


def test_twelve_turns_keep_the_last_ten_and_announce_the_cut():
    history = [message for n in range(12) for message in _turn(f"pregunta {n}", f"respuesta {n}")]

    text = conversation_text(history, "la actual")

    paragraphs = text.split("\n\n")
    assert paragraphs[0] == "[se omitieron 4 mensajes anteriores]"
    assert paragraphs[0] == OMITTED_MARK.format(count=4)
    assert paragraphs[1] == "Cliente: pregunta 2"  # turns 0 and 1 are left out
    assert paragraphs[-2] == "Asistente: respuesta 11"
    assert paragraphs[-1] == "Cliente: la actual"  # always in, on top of the ten
    assert len(paragraphs) == 1 + 20 + 1
    assert "Cliente: pregunta 1" not in paragraphs  # "pregunta 10" and "11" do stay


# --- Masked when stored -------------------------------------------------------


def test_create_ticket_masks_the_conversation(tmp_path):
    db = connect(tmp_path / "t.db")

    create_ticket(
        db,
        client_id="c-001",
        category=CATEGORY_COMPLAINT,
        priority=PRIORITY_NORMAL,
        reason="Reclamo.",
        conversation=f"Cliente: mi clave es Nimbo2024 y pagué con la {CARD}",
    )

    [(conversation,)] = db.execute("SELECT conversation FROM tickets").fetchall()
    assert conversation == f"Cliente: mi clave es {PASSWORD_MASK} y pagué con la {CARD_MASK}"


def test_open_ticket_masks_raw_text_that_got_into_the_session(clients, tmp_path):
    # The history is masked by the core; this checks the second line of defense.
    db = connect(tmp_path / "t.db")
    session = Session(client=clients[0], history=_turn("mi clave es Nimbo2024", "Entendido."))

    open_ticket(session, db, category="reclamo", priority="normal", reason="Reclamo.")

    [(conversation,)] = db.execute("SELECT conversation FROM tickets").fetchall()
    assert "Nimbo2024" not in conversation
    assert PASSWORD_MASK in conversation


def test_add_reason_replaces_the_conversation_masked(tmp_path):
    db = connect(tmp_path / "t.db")
    number = create_ticket(
        db,
        client_id="c-001",
        category=CATEGORY_COMPLAINT,
        priority=PRIORITY_NORMAL,
        reason="Primero.",
        conversation="Cliente: lo de antes",
    )

    add_reason(db, number, "Segundo.", "Cliente: lo de ahora, mi clave es Nimbo2024")

    [(conversation,)] = db.execute("SELECT conversation FROM tickets").fetchall()
    assert conversation == f"Cliente: lo de ahora, mi clave es {PASSWORD_MASK}"


def test_add_reason_without_a_conversation_keeps_the_one_it_had(tmp_path):
    db = connect(tmp_path / "t.db")
    number = create_ticket(
        db,
        client_id="c-001",
        category=CATEGORY_COMPLAINT,
        priority=PRIORITY_NORMAL,
        reason="Primero.",
        conversation="Cliente: lo de antes",
    )

    add_reason(db, number, "Segundo.")

    [(conversation,)] = db.execute("SELECT conversation FROM tickets").fetchall()
    assert conversation == "Cliente: lo de antes"


# --- Through handle_message, with the fake LLM ---------------------------------


def test_an_escalation_in_the_third_turn_keeps_the_previous_turns_and_the_current_message(clients):
    llm = FakeLLM(
        [
            text_response("Hola, ¿en qué te ayudo?"),
            text_response("Eso no lo tengo."),
            tool_use_response(ESCALATE),
            text_response("Te derivé."),
        ]
    )
    assistant = _assistant(llm, clients)
    session = Session()
    handle_message(assistant, session, "hola")
    handle_message(assistant, session, "¿cómo pido un préstamo?")

    handle_message(assistant, session, "quiero hablar con una persona")

    assert _conversations(assistant) == [
        "Cliente: hola\n\n"
        "Asistente: Hola, ¿en qué te ayudo?\n\n"
        "Cliente: ¿cómo pido un préstamo?\n\n"
        "Asistente: Eso no lo tengo.\n\n"
        "Cliente: quiero hablar con una persona"
    ]


def test_the_current_message_is_stored_masked(clients):
    llm = FakeLLM([tool_use_response(ESCALATE), text_response("Te derivé.")])
    assistant = _assistant(llm, clients)

    handle_message(
        assistant, Session(), f"me cobraron con la {CARD}, quiero hablar con una persona"
    )

    [conversation] = _conversations(assistant)
    assert conversation == f"Cliente: me cobraron con la {CARD_MASK}, quiero hablar con una persona"
    assert "4111" not in conversation


def test_the_session_keeps_the_current_message_already_masked(clients):
    # The core masks it; masking again when saving is only the second line of defense.
    llm = FakeLLM([text_response("Nunca compartas tu tarjeta.")])
    assistant = _assistant(llm, clients)
    session = Session()

    handle_message(assistant, session, f"mi tarjeta es {CARD}")

    assert session.current_message == f"mi tarjeta es {CARD_MASK}"


@pytest.mark.parametrize("failure", [_server_error(), RuntimeError("boom")])
def test_a_turn_that_fails_after_the_ticket_still_stores_the_conversation(clients, failure):
    llm = FakeLLM([tool_use_response(ESCALATE), failure])
    assistant = _assistant(llm, clients)

    reply = handle_message(assistant, Session(), "quiero hacer un reclamo")

    assert reply.text == ERROR_MESSAGE
    assert _conversations(assistant) == ["Cliente: quiero hacer un reclamo"]


def test_a_report_stores_the_conversation_too(clients):
    llm = FakeLLM([tool_use_response(REPORT_ABROAD), text_response("Lo reporté.")])
    assistant = _assistant(llm, clients)
    lucia = Session(client=next(c for c in clients if c.id == "c-001"))

    handle_message(assistant, lucia, "no reconozco la compra en el exterior")

    assert _conversations(assistant) == ["Cliente: no reconozco la compra en el exterior"]


@pytest.mark.parametrize("command", ["/logout", "/login +5493515550002", "/ayuda"])
def test_a_command_turn_leaves_no_current_message(clients, command):
    llm = FakeLLM([text_response("Hola.")])
    assistant = _assistant(llm, clients)
    session = Session()
    handle_message(assistant, session, "hola")
    assert session.current_message == "hola"

    handle_message(assistant, session, command)

    assert session.current_message is None


def test_nothing_said_before_a_login_reaches_the_ticket(clients):
    llm = FakeLLM(
        [
            text_response("Entiendo."),
            tool_use_response(ESCALATE),
            text_response("Te derivé."),
        ]
    )
    assistant = _assistant(llm, clients)
    session = Session(client=next(c for c in clients if c.id == "c-001"))
    handle_message(assistant, session, "mi saldo es un desastre")

    handle_message(assistant, session, "/login +5493515550002")
    handle_message(assistant, session, "quiero hablar con una persona")

    [conversation] = _conversations(assistant)
    assert conversation == "Cliente: quiero hablar con una persona"
    assert "desastre" not in conversation
    assert "Entiendo." not in conversation
    [(client_id,)] = assistant.db.execute("SELECT client_id FROM tickets").fetchall()
    assert client_id == "c-002"


def test_a_second_escalation_replaces_the_conversation(clients):
    llm = FakeLLM(
        [
            tool_use_response(ESCALATE),
            text_response("Te derivé."),
            tool_use_response(ESCALATE),
            text_response("Lo sumé a tu número."),
        ]
    )
    assistant = _assistant(llm, clients)
    session = Session()
    handle_message(assistant, session, "quiero hablar con una persona")

    handle_message(assistant, session, "también reclamo un cobro de Netflix")

    assert _conversations(assistant) == [
        "Cliente: quiero hablar con una persona\n\n"
        "Asistente: Te derivé.\n\n"
        "Cliente: también reclamo un cobro de Netflix"
    ]


def test_a_repeated_report_does_not_touch_the_conversation(clients):
    llm = FakeLLM(
        [
            tool_use_response(REPORT_ABROAD),
            text_response("Lo reporté."),
            tool_use_response(REPORT_ABROAD),
            text_response("Ya estaba reportado."),
        ]
    )
    assistant = _assistant(llm, clients)
    lucia = Session(client=next(c for c in clients if c.id == "c-001"))
    handle_message(assistant, lucia, "no reconozco la compra en el exterior")

    handle_message(assistant, lucia, "te repito que no la reconozco")

    assert _conversations(assistant) == ["Cliente: no reconozco la compra en el exterior"]
