"""Conversation metrics: why clients write and whether the assistant could help.

One row per turn in `turns` and what happened in it in `turn_events`, in the
same SQLite file as the tickets. Only values from the closed sets below (or
the title of an FAQ section, which is the bank's text) are ever stored: never
the client's message, the answer, nor anything the LLM wrote, such as a search
query, a reason or the name of a tool that does not exist.
"""

import datetime
import sqlite3
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from nimbo.sensitive import SensitiveKind

# Kinds of turn.
KIND_MESSAGE = "mensaje"
KIND_COMMAND = "comando"

# Outcome of a message turn, in priority order: the first that applies wins.
OUTCOME_ERROR = "error"
OUTCOME_ESCALATED = "derivado"
OUTCOME_WITH_DATA = "con_datos"
OUTCOME_NO_INFORMATION = "sin_informacion"
OUTCOME_NO_TOOLS = "sin_tools"

# Outcome of a command turn: what the command did, never its argument.
COMMAND_LOGIN_OK = "login_ok"
COMMAND_LOGIN_FAILED = "login_fallido"
COMMAND_LOGOUT = "logout"
COMMAND_UNKNOWN = "desconocido"

# Fixed label of a tool's result. LABEL_OK is only used by the tools that give
# data (balance, movements, FAQ with sections); a ticket has its own labels.
LABEL_OK = "ok"
LABEL_NO_RESULTS = "sin_resultados"
LABEL_ERROR = "error"
LABEL_NEW_TICKET = "ticket_nuevo"
LABEL_EXISTING_TICKET = "ticket_existente"
TICKET_LABELS = (LABEL_NEW_TICKET, LABEL_EXISTING_TICKET)

# Name stored for a tool the LLM asked for that does not exist: its name is
# text the LLM wrote.
UNKNOWN_TOOL = "desconocida"

# Kinds of event.
EVENT_TOOL = "tool"
EVENT_FAQ_SECTION = "faq_section"
EVENT_TICKET_CATEGORY = "ticket_category"
EVENT_SENSITIVE = "sensitive"

# Sensitive data found by the filter, in the order they are stored.
SENSITIVE_VALUES: dict[SensitiveKind, str] = {
    SensitiveKind.CARD: "tarjeta",
    SensitiveKind.PASSWORD: "clave",
    SensitiveKind.CODE: "codigo",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY,
    day TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    identified INTEGER NOT NULL,
    kind TEXT NOT NULL,
    outcome TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turn_events (
    id INTEGER PRIMARY KEY,
    turn_id INTEGER NOT NULL REFERENCES turns (id),
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    label TEXT
);
"""
# turns.day: only the date, never the time, so a turn cannot be matched with a
# ticket (which has the client and the exact time). turn_events.label: the
# result of a tool; NULL for the other kinds of event.


class ToolUse(NamedTuple):
    """One tool run in a turn, as the metrics see it: no input, no result text."""

    name: str  # a known tool, or UNKNOWN_TOOL
    label: str
    # (EVENT_FAQ_SECTION, "tarjetas.md > Pérdida o robo") or
    # (EVENT_TICKET_CATEGORY, "reclamo"); None for the other tools.
    topic: tuple[str, str] | None = None


def classify_turn(failed: bool, tools: Sequence[ToolUse]) -> str:
    """The outcome of a message turn: the first that applies, in priority order.

    `failed` is whether the client got the error message. A turn whose tools
    all ended in error is an error too, not "no tools": it did try. An error
    followed by a good call (the LLM fixed its input) gets that call's outcome.
    """
    labels = {tool.label for tool in tools}
    if failed:
        return OUTCOME_ERROR
    if labels & set(TICKET_LABELS):
        return OUTCOME_ESCALATED
    if LABEL_OK in labels:
        return OUTCOME_WITH_DATA
    if LABEL_NO_RESULTS in labels:
        return OUTCOME_NO_INFORMATION
    if tools:
        return OUTCOME_ERROR  # every tool ended in error
    return OUTCOME_NO_TOOLS


def record_turn(
    connection: sqlite3.Connection,
    *,
    day: datetime.date,
    conversation_id: str,
    identified: bool,
    kind: str,
    outcome: str,
    tools: Sequence[ToolUse] = (),
    sensitive: Iterable[SensitiveKind] = (),
) -> int:
    """Store one turn and its events, in order, and return the turn's id.

    Events: each tool (name and label), followed by its topic if it has one,
    then each kind of sensitive data found, always in the same order. All in
    one transaction: if an insert fails, nothing of the turn is kept.
    """
    with connection:  # commit at the end, or roll back if anything fails
        return _insert_turn(
            connection, day, conversation_id, identified, kind, outcome, tools, sensitive
        )


def _insert_turn(
    connection: sqlite3.Connection,
    day: datetime.date,
    conversation_id: str,
    identified: bool,
    kind: str,
    outcome: str,
    tools: Sequence[ToolUse],
    sensitive: Iterable[SensitiveKind],
) -> int:
    cursor = connection.execute(
        "INSERT INTO turns (day, conversation_id, identified, kind, outcome)"
        " VALUES (?, ?, ?, ?, ?)",
        (day.isoformat(), conversation_id, int(identified), kind, outcome),
    )
    turn_id = cursor.lastrowid
    events: list[tuple[str, str, str | None]] = []
    for tool in tools:
        events.append((EVENT_TOOL, tool.name, tool.label))
        if tool.topic is not None:
            topic_kind, topic_value = tool.topic
            events.append((topic_kind, topic_value, None))
    found = set(sensitive)
    events.extend(
        (EVENT_SENSITIVE, value, None) for k, value in SENSITIVE_VALUES.items() if k in found
    )
    connection.executemany(
        "INSERT INTO turn_events (turn_id, kind, value, label) VALUES (?, ?, ?, ?)",
        [(turn_id, event_kind, value, label) for event_kind, value, label in events],
    )
    return turn_id
