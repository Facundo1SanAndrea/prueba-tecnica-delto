"""Tickets for the (simulated) escalation to a person, kept in a small SQLite table.

A ticket gets a gestión number the client can quote later. The number never
has two digits in a row, so the sensitive data filter, which masks a run of 3
to 8 digits near a word like "código", never hides it. The reason is masked
here, before it is stored, so every tool that opens a ticket gets that for free.
"""

import datetime
import secrets
import sqlite3
from collections.abc import Callable
from pathlib import Path

from nimbo.metrics import SCHEMA as METRICS_SCHEMA
from nimbo.sensitive import mask_sensitive

CATEGORY_COMPLAINT = "reclamo"
CATEGORY_NO_INFORMATION = "sin_informacion"
CATEGORY_PERSON_REQUESTED = "pedido_de_persona"
ESCALATION_CATEGORIES = (CATEGORY_COMPLAINT, CATEGORY_NO_INFORMATION, CATEGORY_PERSON_REQUESTED)
# Only report_unrecognized_movement uses it, with high priority: it is left out
# of ESCALATION_CATEGORIES so escalate_to_human rejects it.
CATEGORY_UNRECOGNIZED_MOVEMENT = "movimiento_no_reconocido"

PRIORITY_NORMAL = "normal"
PRIORITY_HIGH = "alta"

NUMBER_PREFIX = "NIM-"
# Without characters that are easy to confuse when read or typed: no I, L, O, 0 or 1.
NUMBER_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"
NUMBER_DIGITS = "23456789"
# Letter, digit, letter, digit, letter, digit: never two digits in a row.
NUMBER_PAIRS = 3
MAX_NUMBER_ATTEMPTS = 5
# Between the reasons of one ticket when the client asks again for something else.
REASON_SEPARATOR = "\n"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    client_id TEXT,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    reason TEXT NOT NULL,
    details TEXT,
    conversation TEXT
)
"""
# details: a JSON with the data of the movement in question, for an
# unrecognized movement; NULL otherwise. conversation: the masked transcript
# of the chat, for the person who handles the ticket.


def _masked(text: str | None) -> str | None:
    return mask_sensitive(text).text if text is not None else None


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the database, creating the file and the tables if needed.

    The metrics tables too: every connection, also the in-memory one of the
    tests, has them, so a missing table never goes unnoticed.
    """
    connection = sqlite3.connect(path)
    connection.execute(SCHEMA)
    connection.executescript(METRICS_SCHEMA)
    connection.commit()
    return connection


def new_ticket_number(choice: Callable[[str], str] = secrets.choice) -> str:
    """Return a random gestión number such as NIM-K7Q4M2.

    `choice` picks one character from a string; secrets.choice by default so
    numbers cannot be guessed, a fake one in tests.
    """
    pairs = (choice(NUMBER_LETTERS) + choice(NUMBER_DIGITS) for _ in range(NUMBER_PAIRS))
    return NUMBER_PREFIX + "".join(pairs)


def create_ticket(
    connection: sqlite3.Connection,
    *,
    client_id: str | None,
    category: str,
    priority: str,
    reason: str,
    details: str | None = None,
    conversation: str | None = None,
    new_number: Callable[[], str] = new_ticket_number,
) -> str:
    """Store a new ticket and return its gestión number.

    The caller decides the client (from the session) and the priority; this
    function never reads them from the LLM. `details` is stored as given: the
    caller builds it from the bank's data. The reason and the conversation are
    masked here, even if the caller already masked them. If a number is
    already taken, another one is generated, up to MAX_NUMBER_ATTEMPTS times.
    """
    masked_reason = mask_sensitive(reason).text
    masked_conversation = _masked(conversation)
    created_at = datetime.datetime.now().isoformat(timespec="seconds")
    for _ in range(MAX_NUMBER_ATTEMPTS):
        number = new_number()
        try:
            with connection:  # commits, or rolls back on error
                connection.execute(
                    "INSERT INTO tickets (number, created_at, client_id, category,"
                    " priority, reason, details, conversation)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        number,
                        created_at,
                        client_id,
                        category,
                        priority,
                        masked_reason,
                        details,
                        masked_conversation,
                    ),
                )
        except sqlite3.IntegrityError as error:
            # Only a repeated number is retried; any other constraint is a bug.
            if "tickets.number" not in str(error):
                raise
            continue
        return number
    raise RuntimeError(f"No unique ticket number after {MAX_NUMBER_ATTEMPTS} attempts")


def find_ticket(
    connection: sqlite3.Connection, *, client_id: str, category: str, movement_id: str
) -> str | None:
    """Return the number of this client's ticket for that movement, or None.

    Compares only the movement_id inside `details` (with json_extract), not the
    whole JSON, so the order of its keys does not matter. It reads the
    database, so it also finds tickets stored by an earlier run.
    """
    row = connection.execute(
        "SELECT number FROM tickets"
        " WHERE client_id = ? AND category = ?"
        " AND json_extract(details, '$.movement_id') = ?"
        " ORDER BY id LIMIT 1",
        (client_id, category, movement_id),
    ).fetchone()
    return row[0] if row is not None else None


def add_reason(
    connection: sqlite3.Connection, number: str, reason: str, conversation: str | None = None
) -> None:
    """Append a new reason to an existing ticket and replace its conversation, both masked.

    For a second escalation in the same conversation: the number stays the
    same, but what the client asked for this time is not lost, and the
    conversation shown is the current one, which explains the new reason.
    """
    masked_reason = mask_sensitive(reason).text
    with connection:
        connection.execute(
            # COALESCE: without a new conversation, the one it had is kept, not erased.
            "UPDATE tickets SET reason = reason || ? || ?,"
            " conversation = COALESCE(?, conversation) WHERE number = ?",
            (REASON_SEPARATOR, masked_reason, _masked(conversation), number),
        )
