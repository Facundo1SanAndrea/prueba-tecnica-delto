"""The assistant's core: what every channel calls, and the tool calling loop with Claude.

handle_message takes the client's text as typed: a command is answered here,
anything else goes through the sensitive data filter and then to run_turn. One
turn sends the conversation so far plus the masked message, runs the tools the
model asks for, and repeats until the model answers with text, up to
MAX_TOOL_ROUNDS rounds of tools. Any failure gives the client a fixed, friendly
message; the technical detail goes to the log.
"""

import logging
import sqlite3
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import anthropic
from anthropic.types import Message, MessageParam, ToolResultBlockParam

from nimbo.clients import Client
from nimbo.faq import Retriever
from nimbo.prompt import SYSTEM_PROMPT
from nimbo.sensitive import SensitiveKind, mask_sensitive
from nimbo.session import Session, handle_command
from nimbo.tools import run_tool, tool_definitions

MODEL = "claude-haiku-5-5"
# Thinking counts toward max_tokens on Haiku 5.5, so this leaves room for it.
MAX_TOKENS = 4096
# Low effort: fast and cheap, enough for a support chat (raise it if the manual
# tests show it falls short on edge cases).
EFFORT = "low"
MAX_TOOL_ROUNDS = 5
# Each round of tools needs one more request; the last one must be the answer.
MAX_REQUESTS = MAX_TOOL_ROUNDS + 1

ERROR_MESSAGE = (
    "Perdón, no pude responder tu mensaje. Probá de nuevo en unos minutos. "
    "Si es urgente, llamá al 0800-555-6462."
)
# Fixed confirmation, one per ticket opened in the turn. No schedule in it: it
# does not repeat data from the FAQ.
TICKET_NOTICE = (
    "Tu número de gestión es {number}. "
    "Con ese número podés seguir tu consulta con el equipo de atención."
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Assistant:
    """What every conversation shares, built once at startup and never changed.

    `llm` is the Anthropic client, or anything with the same messages.create
    (the tests use a fake one).
    """

    llm: anthropic.Anthropic
    retriever: Retriever
    clients: Sequence[Client]
    db: sqlite3.Connection


# Fixed warnings, written here and never by the LLM: one per kind of data found.
WARNINGS: dict[SensitiveKind, str] = {
    SensitiveKind.CARD: (
        "Atención: ocultamos el número de tarjeta que escribiste. "
        "Nunca compartas el número completo de tu tarjeta en una conversación."
    ),
    SensitiveKind.PASSWORD: (
        "Atención: ocultamos la clave que escribiste. "
        "Banco Nimbo nunca te va a pedir tu clave de home banking; no la compartas con nadie."
    ),
    SensitiveKind.CODE: (
        "Atención: ocultamos el código que escribiste. Banco Nimbo nunca te va a pedir "
        "el código de seguridad de tu tarjeta ni el código del token o de un SMS."
    ),
}
# The filter returns a frozenset, which has no order: the order shown comes from here.
WARNING_ORDER = (SensitiveKind.CARD, SensitiveKind.PASSWORD, SensitiveKind.CODE)


@dataclass(frozen=True)
class Reply:
    """What a channel shows: the warnings first, then the text, then the ticket confirmations."""

    warnings: tuple[str, ...]
    text: str
    ticket_notices: tuple[str, ...] = ()


def handle_message(assistant: Assistant, session: Session, text: str) -> Reply:
    """Answer one client message as typed, in this order: command, filter, LLM.

    A command is answered with its fixed text and never reaches the filter nor
    the LLM. Anything else is masked; the LLM and the history only ever see the
    masked text, and the warnings go only to the client. Any unexpected error
    (not only from the API: a bug in a tool, say) gives ERROR_MESSAGE, keeping
    the warnings already found, so one bad message never ends the conversation.

    One confirmation per ticket opened during the turn, by any tool, also when
    the turn fails: the ticket exists anyway and the client needs its number.
    """
    # Only this turn's tickets: whatever a previous turn left is not shown again.
    session.new_tickets.clear()
    session.current_message = None  # a command or a failed filter leaves none
    warnings: tuple[str, ...] = ()
    try:
        command_reply = handle_command(session, text, assistant.clients)
        if command_reply is not None:
            return Reply(warnings=(), text=command_reply)
        filtered = mask_sensitive(text)
        warnings = tuple(WARNINGS[kind] for kind in WARNING_ORDER if kind in filtered.found)
        # Masked, never the text as typed: a ticket opened in this turn keeps it.
        session.current_message = filtered.text
        answer = run_turn(assistant, session, filtered.text)
    except Exception as error:
        _log_unexpected_error(error)
        answer = ERROR_MESSAGE
    notices = tuple(TICKET_NOTICE.format(number=number) for number in session.new_tickets)
    return Reply(warnings=warnings, text=answer, ticket_notices=notices)


def run_turn(assistant: Assistant, session: Session, masked_text: str) -> str:
    """Answer one (already masked) client message, using tools if the model asks.

    Returns the model's final text, or ERROR_MESSAGE if the API fails, the
    model stops for any reason other than finishing or asking for tools, or it
    keeps asking for tools after MAX_TOOL_ROUNDS rounds. Only a turn that
    ended well goes into the history, and only as text (D2): the masked
    message and the final answer, without tool calls or thinking blocks.
    """
    messages: list[MessageParam] = [*session.history, {"role": "user", "content": masked_text}]
    for request_number in range(1, MAX_REQUESTS + 1):
        try:
            response = assistant.llm.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=SYSTEM_PROMPT,
                tools=tool_definitions(session),
                messages=messages,
                output_config={"effort": EFFORT},
            )
        except anthropic.APIError as error:
            _log_api_error(error, request_number)
            return ERROR_MESSAGE

        if response.stop_reason == "end_turn":
            answer = _text_of(response)
            if not answer:
                _log_stop("end_turn without text", response, request_number)
                return ERROR_MESSAGE
            session.history.append({"role": "user", "content": masked_text})
            session.history.append({"role": "assistant", "content": answer})
            return answer

        tool_calls = [block for block in response.content if block.type == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_calls:
            # max_tokens (cut off), refusal (declined for safety) or anything else.
            _log_stop(f"stop_reason={response.stop_reason}", response, request_number)
            return ERROR_MESSAGE
        if request_number == MAX_REQUESTS:
            break  # the model still wants tools: its tools are not run

        # The whole content goes back untouched: Haiku 5.5 needs its thinking
        # blocks returned exactly as they came, together with the tool results.
        messages.append({"role": "assistant", "content": response.content})
        results: list[ToolResultBlockParam] = []
        for call in tool_calls:
            tool_input = call.input if isinstance(call.input, dict) else {}
            outcome = run_tool(call.name, tool_input, session, assistant.retriever, assistant.db)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": outcome.content,
                    "is_error": outcome.is_error,
                }
            )
        # All the results of one response go in a single user message.
        messages.append({"role": "user", "content": results})

    _log_stop(f"still asking for tools after {MAX_TOOL_ROUNDS} rounds", response, MAX_REQUESTS)
    return ERROR_MESSAGE


def _text_of(response: Message) -> str:
    """Join the text blocks; the response may start with thinking blocks."""
    texts = (block.text.strip() for block in response.content if block.type == "text")
    return "\n\n".join(text for text in texts if text)


def _log_unexpected_error(error: Exception) -> None:
    """Log the type of the error and the file and line where it was raised.

    Never the message nor the traceback: either could quote the client's text.
    The innermost frame is where the error was raised; only the file name is
    kept (not the full path, which says nothing useful and shows the user folder).
    """
    frames = traceback.extract_tb(error.__traceback__)
    where = f"{Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else "unknown"
    logger.error("Unexpected error handling a message: %s at %s", type(error).__name__, where)


# The logs never include the client's text, a tool result or str(error): the
# body of an API error could quote the request. The request id is enough to
# find the call in the Anthropic console.


def _log_api_error(error: anthropic.APIError, request_number: int) -> None:
    logger.warning(
        "LLM request %d failed: %s (status=%s, request_id=%s)",
        request_number,
        type(error).__name__,
        getattr(error, "status_code", None),
        getattr(error, "request_id", None),
    )


def _log_stop(reason: str, response: Message, request_number: int) -> None:
    logger.warning(
        "LLM request %d gave no usable answer: %s (message_id=%s)",
        request_number,
        reason,
        response.id,
    )
