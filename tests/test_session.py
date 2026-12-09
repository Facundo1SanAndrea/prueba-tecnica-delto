"""Tests for the session commands: /login, /logout and unknown commands."""

import pytest

from nimbo.clients import Client, load_clients
from nimbo.metrics import COMMAND_LOGIN_FAILED, COMMAND_LOGIN_OK, COMMAND_LOGOUT, COMMAND_UNKNOWN
from nimbo.session import (
    LOGIN_NOT_FOUND,
    LOGIN_OK,
    LOGOUT_NO_SESSION,
    LOGOUT_OK,
    UNKNOWN_COMMAND,
    CommandReply,
    Session,
    handle_command,
)

LUCIA_PHONE = "+5491155550001"
MARTIN_PHONE = "+5493515550002"


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _client(clients: list[Client], client_id: str) -> Client:
    return next(c for c in clients if c.id == client_id)


def _session_with_history(client: Client | None = None) -> Session:
    return Session(
        client=client,
        history=[
            {"role": "user", "content": "¿cuál es mi saldo?"},
            {"role": "assistant", "content": "Tenés $254.300,50 en tu caja de ahorro."},
        ],
    )


# --- Not a command ---


@pytest.mark.parametrize(
    "text",
    ["¿cuál es mi saldo?", "mi teléfono es +5491155550001", "", "   ", "a/login +5491155550001"],
)
def test_text_that_is_not_a_command_returns_none_and_keeps_the_session(clients, text):
    session = _session_with_history()

    assert handle_command(session, text, clients) is None
    assert session.client is None
    assert len(session.history) == 2


# --- /login ---


def test_login_identifies_the_client_and_confirms_with_the_name(clients):
    session = Session()

    reply = handle_command(session, f"/login {LUCIA_PHONE}", clients)

    assert reply == CommandReply(LOGIN_OK.format(name="Lucía Ferreyra"), COMMAND_LOGIN_OK)
    assert reply.text == "Listo, Lucía Ferreyra. Ya podés consultar tus saldos y movimientos."
    assert session.client is not None
    assert session.client.id == "c-001"


@pytest.mark.parametrize(
    "text",
    [
        "/login +54 9 11 5555-0001",  # separators, normalized by find_client_by_phone
        "/login +54 (9) 11 5555 0001",
        "/LOGIN +5491155550001",  # commands are compared without case
        "/Login +5491155550001",
        "   /login +5491155550001  ",  # leading and trailing spaces
        "/login    +5491155550001",  # several spaces between command and phone
    ],
)
def test_login_variants_identify_the_same_client(clients, text):
    session = Session()

    assert handle_command(session, text, clients) == CommandReply(
        LOGIN_OK.format(name="Lucía Ferreyra"), COMMAND_LOGIN_OK
    )
    assert session.client is not None
    assert session.client.id == "c-001"


def test_login_empties_the_history(clients):
    session = _session_with_history()

    handle_command(session, f"/login {LUCIA_PHONE}", clients)

    assert session.history == []


def test_login_while_logged_in_switches_client_and_empties_the_history(clients):
    session = _session_with_history(_client(clients, "c-001"))

    reply = handle_command(session, f"/login {MARTIN_PHONE}", clients)

    assert reply == CommandReply(LOGIN_OK.format(name="Martín Sosa"), COMMAND_LOGIN_OK)
    assert session.client is not None
    assert session.client.id == "c-002"
    assert session.history == []


def test_login_again_as_the_same_client_also_empties_the_history(clients):
    session = _session_with_history(_client(clients, "c-001"))

    handle_command(session, f"/login {LUCIA_PHONE}", clients)

    assert session.client is not None
    assert session.client.id == "c-001"
    assert session.history == []


INVALID_LOGINS = [
    "/login +5491100000000",  # unknown phone
    "/login 5491155550001",  # Lucía's phone without "+"
    "/login +549115555000",  # a prefix of Lucía's phone
    "/login",  # no phone
    "/login   ",  # only spaces after the command
    "/LOGIN hola",
]


NOT_FOUND_REPLY = CommandReply(LOGIN_NOT_FOUND, COMMAND_LOGIN_FAILED)


@pytest.mark.parametrize("text", INVALID_LOGINS)
def test_invalid_login_gives_the_format_message_and_keeps_an_empty_session(clients, text):
    session = Session()

    assert handle_command(session, text, clients) == NOT_FOUND_REPLY
    assert session.client is None


@pytest.mark.parametrize("text", INVALID_LOGINS)
def test_invalid_login_while_logged_in_keeps_the_client_and_the_history(clients, text):
    lucia = _client(clients, "c-001")
    session = _session_with_history(lucia)

    assert handle_command(session, text, clients) == NOT_FOUND_REPLY
    assert session.client is lucia
    assert len(session.history) == 2


def test_not_found_message_shows_the_expected_format():
    assert '"+"' in LOGIN_NOT_FOUND
    assert "/login +54911…" in LOGIN_NOT_FOUND


def test_not_found_message_hints_at_no_valid_phone(clients):
    # Compare digits only, so a phone written with separators would also count.
    message_digits = "".join(char for char in LOGIN_NOT_FOUND if char.isdigit())
    for client in clients:
        phone_digits = "".join(char for char in client.phone if char.isdigit())
        assert phone_digits not in message_digits
        assert client.name not in LOGIN_NOT_FOUND


# --- /logout ---


def test_logout_closes_the_session_and_empties_the_history(clients):
    session = _session_with_history(_client(clients, "c-001"))

    assert handle_command(session, "/logout", clients) == CommandReply(LOGOUT_OK, COMMAND_LOGOUT)
    assert session.client is None
    assert session.history == []


def test_logout_without_a_session_says_so_and_empties_the_history(clients):
    session = _session_with_history()

    assert handle_command(session, "/logout", clients) == CommandReply(
        LOGOUT_NO_SESSION, COMMAND_LOGOUT
    )
    assert session.client is None
    assert session.history == []


@pytest.mark.parametrize("text", ["/LOGOUT", "  /Logout  ", "/logout ahora"])
def test_logout_variants(clients, text):
    session = _session_with_history(_client(clients, "c-001"))

    assert handle_command(session, text, clients) == CommandReply(LOGOUT_OK, COMMAND_LOGOUT)
    assert session.client is None


# --- Unknown commands ---


@pytest.mark.parametrize(
    "text",
    [
        "/ayuda",
        "/start",
        "/",
        "/login+5491155550001",  # no space: not /login, and the phone never reaches the LLM
        "/logins +5491155550001",
    ],
)
def test_unknown_command_gets_the_list_of_valid_commands(clients, text):
    session = _session_with_history()

    # A reply (not None) means the text is handled here and never goes to the LLM.
    assert handle_command(session, text, clients) == CommandReply(UNKNOWN_COMMAND, COMMAND_UNKNOWN)
    assert session.client is None
    assert len(session.history) == 2


def test_unknown_command_message_lists_the_valid_commands():
    assert "/login +54911…" in UNKNOWN_COMMAND
    assert "/logout" in UNKNOWN_COMMAND
