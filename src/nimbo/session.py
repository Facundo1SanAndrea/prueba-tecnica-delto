"""Conversation session and the commands that change it: /login and /logout.

Commands are handled here, before the sensitive data filter and the LLM, so the
phone of a /login never reaches either of them. Every reply is fixed text.
"""

import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple

from anthropic.types import MessageParam

from nimbo.clients import Client, find_client_by_phone
from nimbo.metrics import (
    COMMAND_LOGIN_FAILED,
    COMMAND_LOGIN_OK,
    COMMAND_LOGOUT,
    COMMAND_UNKNOWN,
    ToolUse,
)

LOGIN_COMMAND = "/login"
LOGOUT_COMMAND = "/logout"

LOGIN_OK = "Listo, {name}. Ya podés consultar tus saldos y movimientos."
# Same text for an unknown phone, a phone without "+" and a /login without a
# phone: it never repeats what was typed nor hints at a valid phone.
LOGIN_NOT_FOUND = (
    'No encontré un cliente con ese teléfono. Escribilo con el código de país y el "+", '
    "por ejemplo: /login +54911…"
)
LOGOUT_OK = "Cerraste la sesión. Para volver a consultar tus cuentas, usá /login."
LOGOUT_NO_SESSION = "No hay ninguna sesión abierta."
ROLE_LABELS = {"user": "Cliente", "assistant": "Asistente"}
MAX_TRANSCRIPT_TURNS = 10  # of the history; the current message goes in on top
OMITTED_MARK = "[se omitieron {count} mensajes anteriores]"

UNKNOWN_COMMAND = (
    "No conozco ese comando. Los comandos válidos son /login +54911… "
    "(para identificarte con tu teléfono) y /logout (para cerrar la sesión)."
)


def new_conversation_id() -> str:
    """A random id for the metrics: 16 hex characters, unrelated to who is writing."""
    return secrets.token_hex(8)


@dataclass
class Session:
    """State of one conversation: who is identified and what was said.

    Mutable on purpose: it changes with every command and every turn.
    """

    client: Client | None = None
    history: list[MessageParam] = field(default_factory=list)
    # The ticket of escalate_to_human in this conversation: one per conversation.
    ticket_number: str | None = None
    # Every ticket opened during the current turn, by any tool, in order. The
    # core empties it when a turn starts and shows one confirmation per number.
    new_tickets: list[str] = field(default_factory=list)
    # The client's message of the current turn, already masked. It is not in the
    # history yet when a tool opens a ticket; the core empties it when a turn starts.
    current_message: str | None = None
    # For the metrics: a random id, never derived from the client or the phone,
    # renewed by every successful /login and every /logout.
    conversation_id: str = field(default_factory=new_conversation_id)
    # The tools run in the current turn, as the metrics see them (no input, no
    # result text); the core empties it when a turn starts.
    turn_tools: list[ToolUse] = field(default_factory=list)


class CommandReply(NamedTuple):
    """A command's fixed reply and what it did, for the metrics (never its argument)."""

    text: str
    kind: str


def conversation_text(history: list[MessageParam], current_message: str | None) -> str | None:
    """The conversation for a ticket: who said what, oldest first, current message last.

    Only text is kept in the history (D2), already masked on the client's side.
    At most the last MAX_TRANSCRIPT_TURNS turns of the history go in, plus the
    current message, which always does; a cut is announced at the top. A
    message is never cut in half. Returns None if there is nothing to keep.
    """
    kept = history[-2 * MAX_TRANSCRIPT_TURNS :]
    lines = [f"{ROLE_LABELS[message['role']]}: {message['content']}" for message in kept]
    if current_message is not None:
        lines.append(f"{ROLE_LABELS['user']}: {current_message}")
    if not lines:
        return None
    omitted = len(history) - len(kept)
    if omitted:
        lines.insert(0, OMITTED_MARK.format(count=omitted))
    # A blank line between messages: a message with line breaks stays readable.
    return "\n\n".join(lines)


def handle_command(session: Session, text: str, clients: Iterable[Client]) -> CommandReply | None:
    """Handle a command and return its fixed reply, or None if the text is not a command.

    A command is any text that starts with "/" (leading spaces ignored),
    compared without case. Anything starting with "/" that is not /login or
    /logout gets the list of valid commands, so it never reaches the LLM.
    """
    parts = text.strip().split(maxsplit=1)
    if not parts or not parts[0].startswith("/"):
        return None

    command = parts[0].lower()
    # maxsplit=1 keeps the phone whole: "+54 9 11 5555-0001" is one argument.
    argument = parts[1] if len(parts) > 1 else ""
    if command == LOGIN_COMMAND:
        return _login(session, argument, clients)
    if command == LOGOUT_COMMAND:
        return _logout(session)
    return CommandReply(UNKNOWN_COMMAND, COMMAND_UNKNOWN)


def _login(session: Session, phone: str, clients: Iterable[Client]) -> CommandReply:
    """Identify the client by phone. A failed login leaves the session as it was."""
    client = find_client_by_phone(clients, phone)
    if client is None:
        return CommandReply(LOGIN_NOT_FOUND, COMMAND_LOGIN_FAILED)
    # A new login always starts a new conversation, also when switching
    # clients: one client's data must never stay in another one's context.
    session.client = client
    session.history.clear()
    session.ticket_number = None
    session.conversation_id = new_conversation_id()
    return CommandReply(LOGIN_OK.format(name=client.name), COMMAND_LOGIN_OK)


def _logout(session: Session) -> CommandReply:
    """Close the session and empty the history, with or without a client."""
    had_client = session.client is not None
    session.client = None
    session.history.clear()
    session.ticket_number = None
    session.conversation_id = new_conversation_id()
    return CommandReply(LOGOUT_OK if had_client else LOGOUT_NO_SESSION, COMMAND_LOGOUT)
