"""Terminal channel: chat with the assistant from the console.

The channel only reads lines and prints replies. Commands, the sensitive data
filter and the agent are all in the core (handle_message), so this channel and
Telegram behave the same.
"""

import logging
import os
import sys

import anthropic

from nimbo.agent import Assistant, Reply, handle_message
from nimbo.clients import load_clients
from nimbo.config import db_path, load_env
from nimbo.faq import KeywordRetriever
from nimbo.session import Session
from nimbo.tickets import connect

API_KEY_ENV_VAR = "ANTHROPIC_API_KEY"
# A short timeout and few retries: a stuck request should end in the fixed
# error message, not leave the client waiting the SDK default of 10 minutes.
API_TIMEOUT_SECONDS = 30.0
API_MAX_RETRIES = 2

WELCOME = (
    "Hola, soy el asistente virtual de Banco Nimbo. Podés preguntarme sobre tarjetas, "
    "transferencias, seguridad y atención. Para ver tus saldos y movimientos, escribí /login "
    "seguido de tu teléfono, por ejemplo /login +54911… Para salir, Ctrl+C."
)
MISSING_KEY = (
    "Falta la API key de Anthropic. Copiá .env.example a .env y completá ANTHROPIC_API_KEY."
)
GOODBYE = "¡Hasta luego!"
PROMPT = "> "


def main() -> None:
    """Check the API key, then chat until the input ends or the client hits Ctrl+C."""
    load_env()
    if not os.environ.get(API_KEY_ENV_VAR, "").strip():
        print(MISSING_KEY, file=sys.stderr)
        sys.exit(1)
    # Technical errors go to stderr; the logs never carry the client's text.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    assistant = build_assistant()
    session = Session()
    print(WELCOME)
    try:
        _chat(assistant, session)
    except (EOFError, KeyboardInterrupt):
        # EOFError: the input was closed (Ctrl+D, or Ctrl+Z and Enter on Windows).
        print()  # Ctrl+C leaves the cursor right after the prompt
        print(GOODBYE)


def build_assistant() -> Assistant:
    """The real dependencies: the Anthropic client, the FAQ, the clients and the tickets."""
    llm = anthropic.Anthropic(timeout=API_TIMEOUT_SECONDS, max_retries=API_MAX_RETRIES)
    return Assistant(
        llm=llm, retriever=KeywordRetriever(), clients=load_clients(), db=connect(db_path())
    )


def _chat(assistant: Assistant, session: Session) -> None:
    while True:
        text = input(PROMPT)
        if not text.strip():
            continue  # an empty line never reaches the core
        _show(handle_message(assistant, session, text))


def _show(reply: Reply) -> None:
    """Warnings first, then the answer, then the ticket confirmations, and a blank line."""
    for warning in reply.warnings:
        print(warning)
    print(reply.text)
    for notice in reply.ticket_notices:
        print(notice)
    print()
