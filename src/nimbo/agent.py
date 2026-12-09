"""The assistant's core: the tool calling loop with Claude.

One turn sends the conversation so far plus the client's (already masked)
message, runs the tools the model asks for, and repeats until the model
answers with text, up to MAX_TOOL_ROUNDS rounds of tools. Any failure gives
the client a fixed, friendly message; the technical detail goes to the log.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import anthropic
from anthropic.types import Message, MessageParam, ToolResultBlockParam

from nimbo.clients import Client
from nimbo.faq import Retriever
from nimbo.prompt import SYSTEM_PROMPT
from nimbo.session import Session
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
            outcome = run_tool(call.name, tool_input, session, assistant.retriever)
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
