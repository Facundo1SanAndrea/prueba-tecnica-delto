"""Tests for the tickets table and the gestión numbers."""

import datetime
import json
import re
import sqlite3
from pathlib import Path

import pytest

from nimbo.sensitive import PASSWORD_MASK, mask_sensitive
from nimbo.tickets import (
    CATEGORY_COMPLAINT,
    CATEGORY_UNRECOGNIZED_MOVEMENT,
    ESCALATION_CATEGORIES,
    MAX_NUMBER_ATTEMPTS,
    PRIORITY_HIGH,
    PRIORITY_NORMAL,
    connect,
    create_ticket,
    find_ticket,
    new_ticket_number,
)

# NIM- and letter, digit three times; no I, L, O, 0 or 1.
NUMBER_SHAPE = re.compile(r"NIM-(?:[A-HJKMNP-Z][2-9]){3}")
COLUMNS = [
    "id",
    "number",
    "created_at",
    "client_id",
    "category",
    "priority",
    "reason",
    "details",
    "conversation",
]


@pytest.fixture
def db(tmp_path: Path) -> sqlite3.Connection:
    connection = connect(tmp_path / "tickets.db")
    yield connection
    connection.close()


def _rows(db: sqlite3.Connection) -> list[dict[str, object]]:
    cursor = db.execute(f"SELECT {', '.join(COLUMNS)} FROM tickets ORDER BY id")
    return [dict(zip(COLUMNS, row, strict=True)) for row in cursor]


def _numbers(*numbers: str):
    """A fake generator that returns the given numbers in order."""
    pending = iter(numbers)
    return lambda: next(pending)


def _create(db: sqlite3.Connection, **overrides: object) -> str:
    fields = {
        "client_id": "c-001",
        "category": CATEGORY_COMPLAINT,
        "priority": PRIORITY_NORMAL,
        "reason": "No me llegó una transferencia.",
    }
    return create_ticket(db, **(fields | overrides))


# --- Database ---------------------------------------------------------------


def test_new_database_is_created_with_an_empty_tickets_table(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    assert not path.exists()

    connection = connect(path)

    assert path.is_file()
    columns = [row[1] for row in connection.execute("PRAGMA table_info(tickets)")]
    # No column for the DNI, the phone or the name of the client.
    assert columns == COLUMNS
    assert _rows(connection) == []
    connection.close()


def test_reopening_keeps_the_tickets(tmp_path: Path) -> None:
    path = tmp_path / "tickets.db"
    first = connect(path)
    number = _create(first)
    first.close()

    second = connect(path)

    assert [row["number"] for row in _rows(second)] == [number]
    second.close()


# --- Gestión number ---------------------------------------------------------


def test_numbers_alternate_letter_and_digit_without_confusing_characters() -> None:
    numbers = {new_ticket_number() for _ in range(2000)}

    for number in numbers:
        assert NUMBER_SHAPE.fullmatch(number), number
        assert not re.search(r"\d\d", number), number
    # Random, not a constant: 2000 draws from ~6 million give (almost) no repeats.
    assert len(numbers) > 1990


def test_number_is_built_from_the_given_choice() -> None:
    # A fake choice that always takes the first character of each alphabet.
    assert new_ticket_number(choice=lambda alphabet: alphabet[0]) == "NIM-A2A2A2"


@pytest.mark.parametrize(
    "text",
    [
        "mi código de gestión es NIM-K7Q4M2",
        "el código NIM-B3C4D5 no me sirve",
        "me dieron el NIM-Z9Y8X7 por sms",
        "token NIM-H2J3K4",
    ],
)
def test_the_filter_never_masks_a_gestion_number(text: str) -> None:
    result = mask_sensitive(text)

    assert result.text == text
    assert not result.found


def test_the_filter_never_masks_generated_numbers() -> None:
    for _ in range(500):
        text = f"mi código de gestión es {new_ticket_number()}"
        assert mask_sensitive(text).text == text


# --- create_ticket ----------------------------------------------------------


def test_create_ticket_stores_the_ticket_and_returns_its_number(db: sqlite3.Connection) -> None:
    number = _create(db, new_number=_numbers("NIM-K7Q4M2"))

    assert number == "NIM-K7Q4M2"
    [row] = _rows(db)
    assert row["number"] == "NIM-K7Q4M2"
    assert row["client_id"] == "c-001"
    assert row["category"] == CATEGORY_COMPLAINT
    assert row["priority"] == PRIORITY_NORMAL
    assert row["reason"] == "No me llegó una transferencia."
    # Filled by later features.
    assert row["details"] is None
    assert row["conversation"] is None
    created_at = datetime.datetime.fromisoformat(row["created_at"])
    assert abs(datetime.datetime.now() - created_at) < datetime.timedelta(minutes=1)


def test_ticket_without_a_client_is_stored_with_null(db: sqlite3.Connection) -> None:
    _create(db, client_id=None)

    [row] = _rows(db)
    assert row["client_id"] is None


def test_reason_is_masked_before_it_is_stored(db: sqlite3.Connection) -> None:
    _create(db, reason="No puedo entrar, mi clave es Nimbo2024 y me la rechaza")

    [row] = _rows(db)
    assert row["reason"] == f"No puedo entrar, mi clave es {PASSWORD_MASK} y me la rechaza"
    assert not any("Nimbo2024" in str(value) for value in row.values())


def test_a_taken_number_is_replaced_by_the_next_one(db: sqlite3.Connection) -> None:
    _create(db, new_number=_numbers("NIM-K7Q4M2"))

    number = _create(db, new_number=_numbers("NIM-K7Q4M2", "NIM-B3C4D5"))

    assert number == "NIM-B3C4D5"
    assert [row["number"] for row in _rows(db)] == ["NIM-K7Q4M2", "NIM-B3C4D5"]


def test_gives_up_after_the_maximum_number_of_collisions(db: sqlite3.Connection) -> None:
    _create(db, new_number=_numbers("NIM-K7Q4M2"))
    calls = 0

    def always_taken() -> str:
        nonlocal calls
        calls += 1
        return "NIM-K7Q4M2"

    with pytest.raises(RuntimeError):
        _create(db, new_number=always_taken)

    # The design fixes 5 attempts; compared with the literal so changing the constant fails.
    assert calls == MAX_NUMBER_ATTEMPTS == 5
    assert len(_rows(db)) == 1


def test_other_constraint_errors_are_not_retried(db: sqlite3.Connection) -> None:
    # A missing category is a bug in the caller, not a taken number.
    calls = 0

    def counting() -> str:
        nonlocal calls
        calls += 1
        return f"NIM-K7Q4M{calls + 1}"

    with pytest.raises(sqlite3.IntegrityError):
        _create(db, category=None, new_number=counting)

    assert calls == 1
    assert _rows(db) == []


# --- Unrecognized movements: details and find_ticket ------------------------


def _details(movement_id: str) -> str:
    return json.dumps(
        {
            "movement_id": movement_id,
            "date": "2026-11-25",
            "description": "Compra en el exterior",
            "amount": "-35.90",
            "currency": "USD",
        },
        ensure_ascii=False,
    )


def _report(db: sqlite3.Connection, client_id: str, movement_id: str, **overrides: object) -> str:
    fields = {
        "client_id": client_id,
        "category": CATEGORY_UNRECOGNIZED_MOVEMENT,
        "priority": PRIORITY_HIGH,
        "reason": "El cliente no reconoce este movimiento.",
        "details": _details(movement_id),
    }
    return create_ticket(db, **(fields | overrides))


def test_the_new_category_is_not_an_escalation_category() -> None:
    # escalate_to_human validates against ESCALATION_CATEGORIES: it must reject it.
    assert CATEGORY_UNRECOGNIZED_MOVEMENT == "movimiento_no_reconocido"
    assert CATEGORY_UNRECOGNIZED_MOVEMENT not in ESCALATION_CATEGORIES


def test_details_are_stored_as_given(db: sqlite3.Connection) -> None:
    _report(db, "c-001", "mov-49134d")

    [row] = _rows(db)
    assert row["details"] == _details("mov-49134d")
    assert row["category"] == CATEGORY_UNRECOGNIZED_MOVEMENT
    assert row["priority"] == PRIORITY_HIGH
    assert row["conversation"] is None


def test_find_ticket_finds_the_ticket_of_that_client_and_movement(
    db: sqlite3.Connection,
) -> None:
    number = _report(db, "c-001", "mov-49134d")

    found = find_ticket(
        db, client_id="c-001", category=CATEGORY_UNRECOGNIZED_MOVEMENT, movement_id="mov-49134d"
    )

    assert found == number


def test_find_ticket_compares_only_the_movement_id_not_the_whole_json(
    db: sqlite3.Connection,
) -> None:
    # Same movement_id, other keys and order: still the same movement.
    details = json.dumps({"currency": "USD", "movement_id": "mov-49134d"})
    number = _report(db, "c-001", "mov-49134d", details=details)

    found = find_ticket(
        db, client_id="c-001", category=CATEGORY_UNRECOGNIZED_MOVEMENT, movement_id="mov-49134d"
    )

    assert found == number


@pytest.mark.parametrize(
    ("client_id", "category", "movement_id"),
    [
        ("c-002", CATEGORY_UNRECOGNIZED_MOVEMENT, "mov-49134d"),  # another client
        ("c-001", CATEGORY_COMPLAINT, "mov-49134d"),  # another category
        ("c-001", CATEGORY_UNRECOGNIZED_MOVEMENT, "mov-c61357"),  # another movement
    ],
)
def test_find_ticket_does_not_confuse_another_client_category_or_movement(
    db: sqlite3.Connection, client_id: str, category: str, movement_id: str
) -> None:
    _report(db, "c-001", "mov-49134d")

    assert find_ticket(db, client_id=client_id, category=category, movement_id=movement_id) is None


def test_find_ticket_reads_the_movement_id_field_not_any_text_in_the_details(
    db: sqlite3.Connection,
) -> None:
    # The id of another movement written elsewhere in the JSON is not a match:
    # json_extract reads the field, a text search (LIKE) would find it.
    details = json.dumps({"movement_id": "mov-c61357", "description": "Reintegro de mov-49134d"})
    _report(db, "c-001", "mov-c61357", details=details)

    assert (
        find_ticket(
            db,
            client_id="c-001",
            category=CATEGORY_UNRECOGNIZED_MOVEMENT,
            movement_id="mov-49134d",
        )
        is None
    )


def test_find_ticket_ignores_tickets_without_details(db: sqlite3.Connection) -> None:
    _create(db, category=CATEGORY_UNRECOGNIZED_MOVEMENT)  # details NULL

    assert (
        find_ticket(
            db,
            client_id="c-001",
            category=CATEGORY_UNRECOGNIZED_MOVEMENT,
            movement_id="mov-49134d",
        )
        is None
    )


def test_find_ticket_sees_tickets_of_an_earlier_run(tmp_path: Path) -> None:
    # Another connection to the same file, as after restarting the program.
    first_run = connect(tmp_path / "tickets.db")
    number = _report(first_run, "c-001", "mov-49134d")
    first_run.close()

    second_run = connect(tmp_path / "tickets.db")
    found = find_ticket(
        second_run,
        client_id="c-001",
        category=CATEGORY_UNRECOGNIZED_MOVEMENT,
        movement_id="mov-49134d",
    )
    second_run.close()

    assert found == number
