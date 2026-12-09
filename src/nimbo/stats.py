"""`uv run nimbo-stats`: totals and percentages of the conversation metrics.

Read only: the database is opened with mode=ro, so this command never creates
nimbo.db nor changes it. Percentages of outcomes are over the message turns;
commands are counted apart.
"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from nimbo.config import db_path, load_env
from nimbo.metrics import (
    COMMAND_LOGIN_FAILED,
    COMMAND_LOGIN_OK,
    COMMAND_LOGOUT,
    COMMAND_UNKNOWN,
    EVENT_FAQ_SECTION,
    EVENT_SENSITIVE,
    EVENT_TICKET_CATEGORY,
    EVENT_TOOL,
    KIND_COMMAND,
    KIND_MESSAGE,
    OUTCOME_ERROR,
    OUTCOME_ESCALATED,
    OUTCOME_NO_INFORMATION,
    OUTCOME_NO_TOOLS,
    OUTCOME_WITH_DATA,
    SENSITIVE_VALUES,
    TICKET_LABELS,
)

NO_DATA = "Todavía no hay datos."
TITLE = "Banco Nimbo - medición de conversaciones"
NONE_ROW = "  (ninguno)"
TOP_FAQ_SECTIONS = 5

# Shown in this order, with these names, also when they are zero.
OUTCOME_NAMES = {
    OUTCOME_WITH_DATA: "con datos",
    OUTCOME_ESCALATED: "derivado",
    OUTCOME_NO_INFORMATION: "sin información",
    OUTCOME_NO_TOOLS: "respuesta sin consulta",
    OUTCOME_ERROR: "error",
}
SENSITIVE_NAMES = {"tarjeta": "tarjeta", "clave": "clave", "codigo": "código"}
COMMANDS = (COMMAND_LOGIN_OK, COMMAND_LOGIN_FAILED, COMMAND_LOGOUT, COMMAND_UNKNOWN)

Counts = list[tuple[str, int]]


@dataclass(frozen=True)
class Stats:
    """What nimbo-stats shows. Lists of (name, count) are already in display order."""

    conversations: int  # with at least one message turn; a command alone is not one
    message_turns: int
    identified_turns: int
    outcomes: Counts
    escalated_conversations: int  # with at least one ticket, new or reused
    tools: Counts
    faq_sections: Counts
    ticket_categories: Counts
    sensitive: Counts
    commands: Counts


def collect(connection: sqlite3.Connection) -> Stats:
    """Run the queries. Raises sqlite3.OperationalError if the tables do not exist."""

    def scalar(sql: str, *params: object) -> int:
        return connection.execute(sql, params).fetchone()[0]

    def counts(sql: str, *params: object) -> dict[str, int]:
        return dict(connection.execute(sql, params).fetchall())

    def events(kind: str, limit: int = -1) -> Counts:
        # Most used first; ties by name, so the output is always the same.
        return connection.execute(
            "SELECT value, COUNT(*) AS n FROM turn_events WHERE kind = ?"
            " GROUP BY value ORDER BY n DESC, value LIMIT ?",
            (kind, limit),
        ).fetchall()

    outcomes = counts(
        "SELECT outcome, COUNT(*) FROM turns WHERE kind = ? GROUP BY outcome", KIND_MESSAGE
    )
    commands = counts(
        "SELECT outcome, COUNT(*) FROM turns WHERE kind = ? GROUP BY outcome", KIND_COMMAND
    )
    sensitive = counts(
        "SELECT value, COUNT(*) FROM turn_events WHERE kind = ? GROUP BY value", EVENT_SENSITIVE
    )
    return Stats(
        conversations=scalar(
            "SELECT COUNT(DISTINCT conversation_id) FROM turns WHERE kind = ?", KIND_MESSAGE
        ),
        message_turns=scalar("SELECT COUNT(*) FROM turns WHERE kind = ?", KIND_MESSAGE),
        identified_turns=scalar(
            "SELECT COUNT(*) FROM turns WHERE kind = ? AND identified = 1", KIND_MESSAGE
        ),
        outcomes=[(outcome, outcomes.get(outcome, 0)) for outcome in OUTCOME_NAMES],
        escalated_conversations=scalar(
            "SELECT COUNT(DISTINCT t.conversation_id) FROM turns t"
            " JOIN turn_events e ON e.turn_id = t.id"
            " WHERE e.kind = ? AND e.label IN (?, ?)",
            EVENT_TOOL,
            *TICKET_LABELS,
        ),
        tools=events(EVENT_TOOL),
        faq_sections=events(EVENT_FAQ_SECTION, TOP_FAQ_SECTIONS),
        ticket_categories=events(EVENT_TICKET_CATEGORY),
        sensitive=[(value, sensitive.get(value, 0)) for value in SENSITIVE_VALUES.values()],
        commands=[(command, commands.get(command, 0)) for command in COMMANDS],
    )


def format_stats(stats: Stats) -> str:
    """The report as text: totals, then one block per question."""
    total = stats.message_turns
    lines = [
        TITLE,
        f"Conversaciones: {stats.conversations}   Turnos: {total}   "
        f"Con cliente identificado: {stats.identified_turns} "
        f"({percent(stats.identified_turns, total)})",
        "",
        "Si pudo ayudar (turnos)",
        *_rows(
            [(OUTCOME_NAMES[outcome], n) for outcome, n in stats.outcomes],
            total=total,
        ),
        f"Conversaciones con al menos una derivación: {stats.escalated_conversations} "
        f"de {stats.conversations} "
        f"({percent(stats.escalated_conversations, stats.conversations)})",
        "",
        "Por qué escriben (tools usadas)",
        *_rows(stats.tools),
        "",
        f"Secciones del FAQ más consultadas (hasta {TOP_FAQ_SECTIONS})",
        *_rows(stats.faq_sections),
        "",
        "Tickets por categoría (turnos que derivaron o reportaron)",
        *_rows(stats.ticket_categories),
        "",
        "Datos sensibles detectados",
        *_rows([(SENSITIVE_NAMES[value], n) for value, n in stats.sensitive]),
        "",
        "Comandos (fuera de los porcentajes)",
        *_rows(stats.commands),
    ]
    return "\n".join(lines)


def percent(part: int, total: int) -> str:
    """Argentine style, one decimal: 53,4 %. Zero over zero is 0,0 %."""
    value = 100 * part / total if total else 0.0
    return f"{value:.1f}".replace(".", ",") + " %"


def _rows(pairs: Sequence[tuple[str, int]], *, total: int | None = None) -> list[str]:
    """One aligned line per pair; with a total, also its percentage."""
    if not pairs:
        return [NONE_ROW]
    name_width = max(len(name) for name, _ in pairs)
    count_width = max(len(str(n)) for _, n in pairs)
    rows = []
    for name, n in pairs:
        row = f"  {name.ljust(name_width)}  {str(n).rjust(count_width)}"
        if total is not None:
            row += f"  {percent(n, total).rjust(len('100,0 %'))}"
        rows.append(row)
    return rows


def report(path: Path) -> str:
    """The text nimbo-stats prints for the database at `path`; it never creates it."""
    if not path.exists():
        return NO_DATA
    # mode=ro: read only, and an error instead of creating a missing file.
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        stats = collect(connection)
    except sqlite3.OperationalError:
        return NO_DATA  # a database from before the metrics, without its tables
    finally:
        connection.close()
    if stats.message_turns == 0 and not any(n for _, n in stats.commands):
        return NO_DATA
    return format_stats(stats)


def main() -> None:
    """Entry point of `uv run nimbo-stats`."""
    load_env()  # NIMBO_DB_PATH may be set in .env
    print(report(db_path()))
