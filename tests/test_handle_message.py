"""Tests for handle_message: command, then filter, then LLM. Fake LLM: no API, no key."""

import inspect
import json
import logging

import pytest
from fakes import FakeLLM, FakeRetriever, text_response, tool_use_response

from nimbo.agent import (
    ERROR_MESSAGE,
    WARNING_ORDER,
    WARNINGS,
    Assistant,
    Reply,
    handle_message,
)
from nimbo.clients import Client, load_clients
from nimbo.sensitive import CARD_MASK, CODE_MASK, PASSWORD_MASK, SensitiveKind
from nimbo.session import LOGIN_NOT_FOUND, LOGIN_OK, LOGOUT_OK, UNKNOWN_COMMAND, Session

CARD = "4111 1111 1111 1111"  # passes Luhn
LUCIA_PHONE = "+5491155550001"

CARD_WARNING = WARNINGS[SensitiveKind.CARD]
PASSWORD_WARNING = WARNINGS[SensitiveKind.PASSWORD]
CODE_WARNING = WARNINGS[SensitiveKind.CODE]


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _assistant(llm: FakeLLM, clients: list[Client], retriever=None) -> Assistant:
    retriever = retriever or FakeRetriever([("tarjetas.md", "Pérdida o robo", "Bloqueala.")])
    return Assistant(llm=llm, retriever=retriever, clients=clients)


def _sent_text(request) -> str:
    """The text of the last user message of a request: what the LLM got this turn."""
    return request["messages"][-1]["content"]


def _all_sent(llm: FakeLLM) -> str:
    """Everything sent to the LLM, in every request, as one string to search in."""
    return json.dumps(llm.requests, default=str, ensure_ascii=False)


# --- Order: command, then filter, then LLM ---


def test_login_is_answered_without_any_request_to_the_llm(clients):
    llm = FakeLLM([])  # any call fails the test
    session = Session()

    reply = handle_message(_assistant(llm, clients), session, f"/login {LUCIA_PHONE}")

    assert reply == Reply(warnings=(), text=LOGIN_OK.format(name="Lucía Ferreyra"))
    assert session.client is not None and session.client.id == "c-001"
    assert llm.requests == []


@pytest.mark.parametrize("text", ["/LOGIN +5491155550001", "/logout", "/ayuda", "  /AYUDA ya"])
def test_no_command_reaches_the_llm(clients, text):
    llm = FakeLLM([])

    handle_message(_assistant(llm, clients), Session(), text)

    assert llm.requests == []


def test_unknown_command_gets_the_list_of_commands(clients):
    llm = FakeLLM([])

    reply = handle_message(_assistant(llm, clients), Session(), "/ayuda")

    assert reply == Reply(warnings=(), text=UNKNOWN_COMMAND)
    assert llm.requests == []


def test_a_command_does_not_go_through_the_filter(clients):
    # If the filter ran first, this would give a password warning.
    llm = FakeLLM([])

    reply = handle_message(_assistant(llm, clients), Session(), "/ayuda mi clave es Nimbo2024")

    assert reply == Reply(warnings=(), text=UNKNOWN_COMMAND)
    assert llm.requests == []


def test_a_login_with_a_card_number_is_still_a_command(clients):
    llm = FakeLLM([])

    reply = handle_message(_assistant(llm, clients), Session(), f"/login {CARD}")

    assert reply == Reply(warnings=(), text=LOGIN_NOT_FOUND)
    assert llm.requests == []


def test_the_llm_gets_only_the_masked_text(clients):
    llm = FakeLLM([text_response("Bloqueala desde la app.")])

    reply = handle_message(
        _assistant(llm, clients), Session(), f"mi tarjeta es {CARD}, ¿me la bloquean?"
    )

    assert _sent_text(llm.requests[0]) == f"mi tarjeta es {CARD_MASK}, ¿me la bloquean?"
    assert CARD not in _all_sent(llm)
    assert reply == Reply(warnings=(CARD_WARNING,), text="Bloqueala desde la app.")


# --- Warnings: fixed, one per kind, in order, only for the client ---


def test_three_kinds_give_three_warnings_in_order(clients):
    llm = FakeLLM([text_response("ok")])
    text = f"mi tarjeta es {CARD}, mi clave es Nimbo2024 y el cvv 123"

    reply = handle_message(_assistant(llm, clients), Session(), text)

    assert reply.warnings == (CARD_WARNING, PASSWORD_WARNING, CODE_WARNING)
    assert _sent_text(llm.requests[0]) == (
        f"mi tarjeta es {CARD_MASK}, mi clave es {PASSWORD_MASK} y el cvv {CODE_MASK}"
    )


def test_order_holds_whatever_the_order_in_the_message(clients):
    llm = FakeLLM([text_response("ok")])
    text = f"el cvv 123, la clave: Nimbo2024 y la tarjeta {CARD}"

    reply = handle_message(_assistant(llm, clients), Session(), text)

    assert reply.warnings == (CARD_WARNING, PASSWORD_WARNING, CODE_WARNING)


def test_one_warning_per_kind_even_if_it_appears_twice(clients):
    llm = FakeLLM([text_response("ok")])

    reply = handle_message(
        _assistant(llm, clients), Session(), "el cvv es 123 y el pin es 4567, mi clave es abc1"
    )

    assert reply.warnings == (PASSWORD_WARNING, CODE_WARNING)


def test_no_sensitive_data_no_warning(clients):
    llm = FakeLLM([text_response("El límite es...")])

    reply = handle_message(
        _assistant(llm, clients), Session(), "¿cuál es el límite de transferencias?"
    )

    assert reply == Reply(warnings=(), text="El límite es...")
    assert _sent_text(llm.requests[0]) == "¿cuál es el límite de transferencias?"


def test_warnings_are_fixed_texts_without_emojis():
    assert set(WARNINGS) == set(SensitiveKind) == set(WARNING_ORDER)
    assert WARNING_ORDER == (SensitiveKind.CARD, SensitiveKind.PASSWORD, SensitiveKind.CODE)
    # Word for word as in decision 9 of the design.
    assert CARD_WARNING == (
        "Atención: ocultamos el número de tarjeta que escribiste. "
        "Nunca compartas el número completo de tu tarjeta en una conversación."
    )
    assert PASSWORD_WARNING == (
        "Atención: ocultamos la clave que escribiste. "
        "Banco Nimbo nunca te va a pedir tu clave de home banking; no la compartas con nadie."
    )
    assert CODE_WARNING == (
        "Atención: ocultamos el código que escribiste. Banco Nimbo nunca te va a pedir "
        "el código de seguridad de tu tarjeta ni el código del token o de un SMS."
    )
    for warning in WARNINGS.values():
        assert warning.startswith("Atención: ocultamos")
        # Spanish letters only: the Windows console may not show emojis.
        assert all(ord(char) < 0x2000 for char in warning)


def test_warnings_are_never_sent_to_the_llm_nor_kept(clients):
    llm = FakeLLM([text_response("Primera."), text_response("Segunda.")])
    assistant = _assistant(llm, clients)
    session = Session()

    handle_message(assistant, session, "mi clave es Nimbo2024")
    handle_message(assistant, session, "gracias")

    sent = _all_sent(llm)
    for warning in WARNINGS.values():
        assert warning not in sent
        assert warning not in str(session.history)


@pytest.mark.parametrize(
    ("text", "masked", "warning"),
    [
        (CARD, CARD_MASK, CARD_WARNING),
        ("mi clave es Nimbo2024", f"mi clave es {PASSWORD_MASK}", PASSWORD_WARNING),
        ("cvv 123", f"cvv {CODE_MASK}", CODE_WARNING),
    ],
)
def test_a_message_with_only_sensitive_data_still_gets_an_answer(clients, text, masked, warning):
    llm = FakeLLM([text_response("No compartas esos datos. ¿En qué te ayudo?")])

    reply = handle_message(_assistant(llm, clients), Session(), text)

    assert _sent_text(llm.requests[0]) == masked
    assert reply == Reply(warnings=(warning,), text="No compartas esos datos. ¿En qué te ayudo?")


def test_warning_comes_even_if_the_llm_fails(clients):
    llm = FakeLLM([RuntimeError("boom")])

    reply = handle_message(_assistant(llm, clients), Session(), "mi clave es Nimbo2024")

    assert reply == Reply(warnings=(PASSWORD_WARNING,), text=ERROR_MESSAGE)


# --- History: only the masked text ---


def test_history_keeps_only_the_masked_text(clients):
    llm = FakeLLM([text_response("Ya la oculté.")])
    session = Session()

    handle_message(_assistant(llm, clients), session, "mi clave es Nimbo2024")

    assert session.history == [
        {"role": "user", "content": f"mi clave es {PASSWORD_MASK}"},
        {"role": "assistant", "content": "Ya la oculté."},
    ]


def test_a_password_never_reaches_a_request_nor_the_history_in_later_turns(clients):
    llm = FakeLLM([text_response("Primera."), text_response("Segunda.")])
    assistant = _assistant(llm, clients)
    session = Session()

    handle_message(assistant, session, "mi clave es Nimbo2024")
    handle_message(assistant, session, "¿y ahora?")

    assert "Nimbo2024" not in _all_sent(llm)
    assert "Nimbo2024" not in str(session.history)
    # The second request carries the first turn, masked.
    assert llm.requests[1]["messages"][0] == {
        "role": "user",
        "content": f"mi clave es {PASSWORD_MASK}",
    }


def test_logout_empties_the_history(clients):
    llm = FakeLLM([text_response("Hola.")])
    assistant = _assistant(llm, clients)
    session = Session()
    handle_message(assistant, session, f"/login {LUCIA_PHONE}")
    handle_message(assistant, session, "hola")
    assert len(session.history) == 2

    reply = handle_message(assistant, session, "/logout")

    assert reply == Reply(warnings=(), text=LOGOUT_OK)
    assert session.history == []
    assert session.client is None


# --- Unexpected errors: fixed message, only the type in the log ---


CLIENT_TEXT = "mi dirección es Calle Falsa 123"


def test_an_unexpected_error_from_the_llm_gives_the_fixed_message(clients, caplog):
    llm = FakeLLM([RuntimeError(f"broke while reading: {CLIENT_TEXT}")])
    session = Session()

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        reply = handle_message(_assistant(llm, clients), session, CLIENT_TEXT)

    assert reply == Reply(warnings=(), text=ERROR_MESSAGE)
    assert session.history == []
    assert "RuntimeError" in caplog.text
    assert "Calle Falsa" not in caplog.text
    # No traceback either: it could show the message too.
    assert all(record.exc_info is None for record in caplog.records)


class _BrokenRetriever:
    """A retriever with a bug: what an error outside the API looks like."""

    raised_at: int | None = None

    def search(self, query, limit=3):
        self.raised_at = inspect.currentframe().f_lineno + 1
        raise KeyError(f"no index for {query!r}")


def test_an_error_inside_a_tool_gives_the_fixed_message(clients, caplog):
    llm = FakeLLM([tool_use_response(("search_faq", {"query": CLIENT_TEXT}))])
    retriever = _BrokenRetriever()
    session = Session()

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        reply = handle_message(_assistant(llm, clients, retriever=retriever), session, CLIENT_TEXT)

    assert reply == Reply(warnings=(), text=ERROR_MESSAGE)
    assert session.history == []
    assert "KeyError" in caplog.text
    assert "Calle Falsa" not in caplog.text


def test_the_log_says_where_the_unexpected_error_was_raised(clients, caplog):
    llm = FakeLLM([tool_use_response(("search_faq", {"query": CLIENT_TEXT}))])
    retriever = _BrokenRetriever()

    with caplog.at_level(logging.WARNING, logger="nimbo"):
        handle_message(_assistant(llm, clients, retriever=retriever), Session(), CLIENT_TEXT)

    # The line of the raise inside the broken retriever, not where it was caught.
    (record,) = caplog.records
    assert record.getMessage() == (
        f"Unexpected error handling a message: KeyError at "
        f"test_handle_message.py:{retriever.raised_at}"
    )
    # Only the file name, never the full path (it would show the user folder).
    assert "tests" not in record.getMessage()
    assert record.exc_info is None


def test_the_conversation_goes_on_after_an_unexpected_error(clients):
    llm = FakeLLM([ValueError("boom"), text_response("Ahora sí.")])
    assistant = _assistant(llm, clients)
    session = Session()

    assert handle_message(assistant, session, "uno").text == ERROR_MESSAGE
    assert handle_message(assistant, session, "dos").text == "Ahora sí."
    assert llm.requests[1]["messages"] == [{"role": "user", "content": "dos"}]


def test_keyboard_interrupt_is_not_swallowed(clients):
    # Ctrl+C must reach the channel, which says goodbye; it is not an error.
    llm = FakeLLM([KeyboardInterrupt()])

    with pytest.raises(KeyboardInterrupt):
        handle_message(_assistant(llm, clients), Session(), "hola")
