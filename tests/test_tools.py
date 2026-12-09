"""Tests for the tools the LLM can call, grouped by the guarantee each one checks."""

import datetime
import json
import re

import pytest
from fakes import FakeRetriever

from nimbo.clients import Client, load_clients
from nimbo.faq import KeywordRetriever
from nimbo.session import Session, handle_command
from nimbo.tickets import (
    CATEGORY_COMPLAINT,
    CATEGORY_UNRECOGNIZED_MOVEMENT,
    PRIORITY_HIGH,
    PRIORITY_NORMAL,
    REASON_SEPARATOR,
    connect,
)
from nimbo.tools import (
    CATEGORY_ERROR,
    CURRENCY_ERROR,
    ESCALATE_TO_HUMAN,
    ESCALATE_TO_HUMAN_TOOL,
    GET_BALANCE,
    GET_MONTHLY_SUMMARY,
    GET_MOVEMENTS,
    LIMIT_ERROR,
    MOVEMENT_ERROR,
    NO_FAQ_RESULTS,
    NO_MOVEMENTS_NOTE,
    QUERY_ERROR,
    REASON_ERROR,
    REPORT_NOTE,
    REPORT_UNRECOGNIZED_MOVEMENT,
    SEARCH_FAQ,
    UNAVAILABLE_TOOL_ERROR,
    UNRECOGNIZED_MOVEMENT_REASON,
    format_date,
    open_ticket,
    run_tool,
    tool_definitions,
)

# The tests of the other tools never open a ticket; escalation tests use their own db.
NO_TICKETS_DB = connect(":memory:")

FAQ_SECTIONS = [
    ("tarjetas.md", "Tarjetas > Pérdida o robo", "Bloqueala desde la app o llamá al 0800."),
    ("transferencias.md", "Transferencias", "Las transferencias son inmediatas."),
]


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


@pytest.fixture
def retriever() -> FakeRetriever:
    return FakeRetriever(FAQ_SECTIONS)


def _session(clients: list[Client], client_id: str) -> Session:
    return Session(client=next(c for c in clients if c.id == client_id))


def _names(session: Session) -> list[str]:
    return [tool["name"] for tool in tool_definitions(session)]


def _run(name, tool_input, session, retriever):
    outcome = run_tool(name, tool_input, session, retriever, NO_TICKETS_DB)
    assert not outcome.is_error, outcome.content
    return json.loads(outcome.content)


# --- (1) The client comes from the session; no tool has a client parameter ---

ALLOWED_PARAMETERS = {
    "query",
    "limit",
    "currency",
    "reason",
    "category",
    "movement_id",
    "month",
}
CLIENT_LIKE = re.compile(r"client|id|phone|tel|dni|doc|name|nombre|user", re.IGNORECASE)
# Matches CLIENT_LIKE ("id") but names a movement, searched only among the
# movements of the session client (see section 8).
NOT_A_CLIENT = {"movement_id"}


def test_no_tool_definition_has_a_client_parameter(clients):
    for tool in tool_definitions(_session(clients, "c-001")):
        parameters = set(tool["input_schema"].get("properties", {}))
        assert parameters <= ALLOWED_PARAMETERS, tool["name"]
        suspicious = parameters - NOT_A_CLIENT
        assert not any(CLIENT_LIKE.search(parameter) for parameter in suspicious), tool["name"]
        assert not set(tool["input_schema"].get("required", [])) - ALLOWED_PARAMETERS


def test_account_tool_parameters_are_exactly_the_expected_ones(clients):
    tools = {tool["name"]: tool for tool in tool_definitions(_session(clients, "c-001"))}
    assert tools[GET_BALANCE]["input_schema"]["properties"] == {}
    assert set(tools[GET_MOVEMENTS]["input_schema"]["properties"]) == {"limit", "currency"}
    assert set(tools[SEARCH_FAQ]["input_schema"]["properties"]) == {"query"}
    report = tools[REPORT_UNRECOGNIZED_MOVEMENT]["input_schema"]
    assert set(report["properties"]) == {"movement_id", "reason"}
    assert report["required"] == ["movement_id"]
    summary = tools[GET_MONTHLY_SUMMARY]["input_schema"]
    assert set(summary["properties"]) == {"month"}
    assert summary["required"] == ["month"]


@pytest.mark.parametrize(
    "smuggled",
    [{"client_id": "c-002"}, {"phone": "+5493515550002"}, {"client": "Martín Sosa"}],
)
def test_account_tools_use_the_session_client_whatever_the_input_says(clients, retriever, smuggled):
    lucia = _session(clients, "c-001")

    balance = _run(GET_BALANCE, smuggled, lucia, retriever)
    movements = _run(GET_MOVEMENTS, smuggled, lucia, retriever)

    assert balance == _run(GET_BALANCE, {}, lucia, retriever)
    assert movements == _run(GET_MOVEMENTS, {}, lucia, retriever)
    assert "-$18.500,00" not in json.dumps(balance, ensure_ascii=False)  # Martín's balance
    assert "Sueldo" not in json.dumps(movements, ensure_ascii=False)  # Martín's movement


# --- (2) Without an identified client only search_faq is offered (and runs) ---


def test_without_a_client_no_account_tools_are_offered():
    assert _names(Session()) == [SEARCH_FAQ, ESCALATE_TO_HUMAN]


def test_with_a_client_the_six_tools_are_offered(clients):
    assert _names(_session(clients, "c-001")) == [
        SEARCH_FAQ,
        ESCALATE_TO_HUMAN,
        GET_BALANCE,
        GET_MOVEMENTS,
        REPORT_UNRECOGNIZED_MOVEMENT,
        GET_MONTHLY_SUMMARY,
    ]


@pytest.mark.parametrize(
    ("name", "tool_input"),
    [
        (GET_BALANCE, {}),
        (GET_MOVEMENTS, {}),
        (GET_MOVEMENTS, {"limit": 3, "currency": "ARS"}),
        (GET_MONTHLY_SUMMARY, {"month": "2026-11"}),
    ],
)
def test_account_tool_without_a_client_is_an_error_and_does_not_run(retriever, name, tool_input):
    outcome = run_tool(name, tool_input, Session(), retriever, NO_TICKETS_DB)

    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=name)


@pytest.mark.parametrize("name", ["transfer_money", "get_client", "", "GET_BALANCE"])
def test_unknown_tool_is_an_error_even_with_a_client(clients, retriever, name):
    outcome = run_tool(name, {}, _session(clients, "c-001"), retriever, NO_TICKETS_DB)

    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=name)


def test_search_faq_runs_without_a_client(retriever):
    assert not run_tool(SEARCH_FAQ, {"query": "robo"}, Session(), retriever, NO_TICKETS_DB).is_error


# --- (3) Built from Account and Movement: never the DNI nor the phone ---


@pytest.mark.parametrize("client_id", ["c-001", "c-002", "c-003"])
def test_account_tools_never_contain_the_dni_nor_the_phone(clients, retriever, client_id):
    session = _session(clients, client_id)
    client = session.client
    assert client is not None
    phone_digits = client.phone.lstrip("+")

    for name, tool_input in [
        (GET_BALANCE, {}),
        (GET_MOVEMENTS, {"limit": 20}),
        (GET_MONTHLY_SUMMARY, {"month": "2026-11"}),
    ]:
        content = run_tool(name, tool_input, session, retriever, NO_TICKETS_DB).content
        assert client.document not in content
        assert phone_digits not in content
        assert client.id not in content


@pytest.mark.parametrize("client_id", ["c-001", "c-002", "c-003"])
def test_account_tool_results_have_only_account_and_movement_fields(clients, retriever, client_id):
    session = _session(clients, client_id)

    balance = _run(GET_BALANCE, {}, session, retriever)
    assert set(balance) == {"accounts"}
    for account in balance["accounts"]:
        assert set(account) == {"type", "currency", "balance"}

    movements = _run(GET_MOVEMENTS, {"limit": 20}, session, retriever)
    assert set(movements) in ({"movements"}, {"movements", "note"})
    for movement in movements["movements"]:
        assert set(movement) == {"id", "date", "description", "amount"}


# --- (4) Amounts with format_amount and dates as dd/mm/aaaa ---


def test_balance_of_lucia_in_two_currencies(clients, retriever):
    assert _run(GET_BALANCE, {}, _session(clients, "c-001"), retriever) == {
        "accounts": [
            {"type": "Caja de ahorro", "currency": "ARS", "balance": "$254.300,50"},
            {"type": "Caja de ahorro", "currency": "USD", "balance": "USD 1.200,00"},
        ]
    }


def test_negative_balance_of_martin(clients, retriever):
    assert _run(GET_BALANCE, {}, _session(clients, "c-002"), retriever) == {
        "accounts": [{"type": "Cuenta corriente", "currency": "ARS", "balance": "-$18.500,00"}]
    }


def test_zero_balance_of_ana(clients, retriever):
    assert _run(GET_BALANCE, {}, _session(clients, "c-003"), retriever) == {
        "accounts": [{"type": "Caja de ahorro", "currency": "ARS", "balance": "$0,00"}]
    }


def test_movements_of_lucia_with_formatted_dates_and_amounts(clients, retriever):
    assert _run(GET_MOVEMENTS, {}, _session(clients, "c-001"), retriever) == {
        "movements": [
            {
                "id": "mov-c61357",
                "date": "28/11/2026",
                "description": "Supermercado La Esquina",
                "amount": "-$45.200,00",
            },
            {
                "id": "mov-e69c47",
                "date": "27/11/2026",
                "description": "Transferencia recibida - M. Gómez",
                "amount": "$120.000,00",
            },
            {
                "id": "mov-49134d",
                "date": "25/11/2026",
                "description": "Compra en el exterior",
                "amount": "-USD 35,90",
            },
        ]
    }


@pytest.mark.parametrize("currency", ["usd", "USD", "Usd"])
def test_movements_filtered_by_currency(clients, retriever, currency):
    assert _run(GET_MOVEMENTS, {"currency": currency}, _session(clients, "c-001"), retriever) == {
        "movements": [
            {
                "id": "mov-49134d",  # the same id as without the filter
                "date": "25/11/2026",
                "description": "Compra en el exterior",
                "amount": "-USD 35,90",
            }
        ]
    }


def test_results_keep_accents_readable(clients, retriever):
    content = run_tool(
        GET_MOVEMENTS, {}, _session(clients, "c-002"), retriever, NO_TICKETS_DB
    ).content
    assert "Débito automático - Luz" in content


@pytest.mark.parametrize(
    ("date", "expected"),
    [
        (datetime.date(2026, 11, 28), "28/11/2026"),
        (datetime.date(2026, 1, 5), "05/01/2026"),  # leading zeros, day before month
        (datetime.date(2026, 12, 9), "09/12/2026"),
    ],
)
def test_format_date_is_argentine(date, expected):
    assert format_date(date) == expected


# --- (5) limit following C2 ---


@pytest.mark.parametrize(("limit", "expected"), [(1, 1), (2, 2), ("2", 2), ("1", 1), ("20", 3)])
def test_valid_limits_including_digit_strings(clients, retriever, limit, expected):
    result = _run(GET_MOVEMENTS, {"limit": limit}, _session(clients, "c-001"), retriever)
    assert len(result["movements"]) == expected


def test_default_limit_is_five(clients, retriever):
    # Martín and Lucía have fewer than 5 movements, so a client with more is built here.
    lucia = next(c for c in clients if c.id == "c-001")
    many = Client(
        id="c-999",
        name="Prueba",
        document="1",
        phone="+1",
        accounts=lucia.accounts,
        movements=lucia.movements * 3,
    )
    result = _run(GET_MOVEMENTS, {}, Session(client=many), retriever)
    assert len(result["movements"]) == 5


@pytest.mark.parametrize(
    "limit",
    [
        True,
        False,
        "cinco",
        5.5,
        5.0,
        "5.0",
        " 5",
        "-3",
        "²",
        "٣",
        "",
        None,
        [5],
        0,
        21,
        50,
        -1,
        "0",
    ],
)
def test_invalid_limits_are_an_error(clients, retriever, limit):
    outcome = run_tool(
        GET_MOVEMENTS, {"limit": limit}, _session(clients, "c-001"), retriever, NO_TICKETS_DB
    )

    assert outcome.is_error
    assert outcome.content == LIMIT_ERROR
    assert "entre 1 y 20" in outcome.content


def test_invalid_limit_is_an_error_even_without_movements(clients, retriever):
    outcome = run_tool(
        GET_MOVEMENTS, {"limit": 50}, _session(clients, "c-003"), retriever, NO_TICKETS_DB
    )

    assert outcome.is_error
    assert outcome.content == LIMIT_ERROR


@pytest.mark.parametrize("currency", [5, ["USD"], True])
def test_invalid_currency_is_an_error(clients, retriever, currency):
    outcome = run_tool(
        GET_MOVEMENTS, {"currency": currency}, _session(clients, "c-001"), retriever, NO_TICKETS_DB
    )

    assert outcome.is_error
    assert outcome.content == CURRENCY_ERROR


# --- (6) search_faq: no score, and the fixed text when nothing matches ---


def test_search_faq_returns_source_title_and_text_without_score(retriever):
    outcome = run_tool(
        SEARCH_FAQ, {"query": "robo de tarjetas"}, Session(), retriever, NO_TICKETS_DB
    )

    assert not outcome.is_error
    assert "score" not in outcome.content
    sections = json.loads(outcome.content)["sections"]
    assert sections[0] == {
        "source": "tarjetas.md",
        "title": "Tarjetas > Pérdida o robo",
        "text": "Bloqueala desde la app o llamá al 0800.",
    }
    for section in sections:
        assert set(section) == {"source", "title", "text"}


def test_search_faq_without_results_gives_the_fixed_text(retriever):
    outcome = run_tool(
        SEARCH_FAQ, {"query": "préstamo hipotecario"}, Session(), retriever, NO_TICKETS_DB
    )

    assert not outcome.is_error
    assert outcome.content == NO_FAQ_RESULTS


def test_no_results_text_tells_the_llm_what_to_do():
    assert "otras palabras" in NO_FAQ_RESULTS
    assert "no tenés esa información" in NO_FAQ_RESULTS
    assert "0800-555-6462" in NO_FAQ_RESULTS
    assert "persona del equipo de atención" in NO_FAQ_RESULTS


def test_escalate_description_says_to_call_it_right_away_without_asking_for_more_data():
    # Observed with the real API: for Martín's complaint the model asked for the
    # concept, date, amount and account before deriving.
    description = ESCALATE_TO_HUMAN_TOOL["description"]
    assert (
        "Si el cliente pide un reclamo o una persona, llamala enseguida con lo que ya contó "
        "como motivo; no pidas más datos."
    ) in description


def test_escalate_description_says_the_ticket_takes_the_session_client_and_never_needs_login():
    # Observed with the real API: logged in as Martín, the model asked for /login
    # "so the ticket is in your name". The client comes from the session.
    description = ESCALATE_TO_HUMAN_TOOL["description"]
    assert (
        "El ticket queda asociado automáticamente al cliente identificado en esta "
        "conversación, si lo hay; nunca pidas /login para derivar."
    ) in description


def test_no_results_text_offers_derivation_for_any_question_with_the_0800_as_alternative():
    # add-human-escalation: derivation is offered for any unanswered question,
    # not only for complaints, and the 0800 stays as the other way out.
    assert "ofrecele derivar su consulta a una persona del equipo de atención" in NO_FAQ_RESULTS
    assert "o llamar al 0800-555-6462 (lunes a viernes de 9 a 18 h)" in NO_FAQ_RESULTS
    assert "si es un reclamo" not in NO_FAQ_RESULTS


def test_search_faq_with_the_real_faq_finds_loss_or_theft():
    outcome = run_tool(
        SEARCH_FAQ, {"query": "robo de tarjeta"}, Session(), KeywordRetriever(), NO_TICKETS_DB
    )

    titles = [section["title"] for section in json.loads(outcome.content)["sections"]]
    assert "Tarjetas > Pérdida o robo" in titles


@pytest.mark.parametrize("tool_input", [{}, {"query": None}, {"query": 5}])
def test_search_faq_without_a_text_query_is_an_error(retriever, tool_input):
    outcome = run_tool(SEARCH_FAQ, tool_input, Session(), retriever, NO_TICKETS_DB)

    assert outcome.is_error
    assert outcome.content == QUERY_ERROR


# --- (7) No movements and an unknown currency give the same neutral note ---


@pytest.mark.parametrize(
    ("client_id", "tool_input"),
    [
        ("c-003", {}),  # Ana has no movements at all
        ("c-003", {"currency": "ARS"}),
        ("c-001", {"currency": "EUR"}),  # Lucía has no account in EUR
        ("c-002", {"currency": "USD"}),  # Martín has no USD movements
    ],
)
def test_no_movements_give_an_empty_list_and_the_neutral_note(
    clients, retriever, client_id, tool_input
):
    outcome = run_tool(
        GET_MOVEMENTS, tool_input, _session(clients, client_id), retriever, NO_TICKETS_DB
    )

    assert not outcome.is_error
    assert json.loads(outcome.content) == {"movements": [], "note": NO_MOVEMENTS_NOTE}
    assert NO_MOVEMENTS_NOTE == "No hay movimientos para mostrar."


# --- (7) escalate_to_human: tickets with the client of the session ---------


@pytest.fixture
def db(tmp_path):
    connection = connect(tmp_path / "tickets.db")
    yield connection
    connection.close()


def _tickets(db) -> list[tuple]:
    query = "SELECT number, client_id, category, priority, reason FROM tickets ORDER BY id"
    return db.execute(query).fetchall()


def _escalate(session, db, retriever, **tool_input):
    tool_input = {"reason": "No me llegó una transferencia.", "category": "reclamo"} | tool_input
    return run_tool(ESCALATE_TO_HUMAN, tool_input, session, retriever, db)


def test_escalate_schema_has_only_reason_and_category():
    [tool] = [t for t in tool_definitions(Session()) if t["name"] == ESCALATE_TO_HUMAN]

    assert set(tool["input_schema"]["properties"]) == {"reason", "category"}
    assert set(tool["input_schema"]["required"]) == {"reason", "category"}


def test_escalate_opens_a_ticket_for_the_client_of_the_session(clients, retriever, db):
    session = _session(clients, "c-001")

    outcome = _escalate(session, db, retriever)

    assert not outcome.is_error
    result = json.loads(outcome.content)
    assert result == {"ticket_number": result["ticket_number"], "already_created": False}
    assert _tickets(db) == [
        (
            result["ticket_number"],
            "c-001",
            CATEGORY_COMPLAINT,
            PRIORITY_NORMAL,
            "No me llegó una transferencia.",
        ),
    ]
    assert session.ticket_number == result["ticket_number"]
    assert session.new_tickets == [result["ticket_number"]]


def test_escalate_ignores_a_client_and_a_priority_sent_by_the_llm(clients, retriever, db):
    session = _session(clients, "c-001")

    _escalate(session, db, retriever, client_id="c-002", priority="alta")

    [(_, client_id, _, priority, _)] = _tickets(db)
    assert client_id == "c-001"
    assert priority == PRIORITY_NORMAL


def test_escalate_without_a_client_stores_no_client(retriever, db):
    session = Session()

    outcome = _escalate(session, db, retriever, client_id="c-002")

    assert not outcome.is_error
    [(_, client_id, _, _, _)] = _tickets(db)
    assert client_id is None


def test_escalated_reason_never_stores_the_dni(clients, retriever, db):
    lucia = next(c for c in clients if c.id == "c-001")

    _escalate(_session(clients, "c-001"), db, retriever)

    stored = json.dumps(_tickets(db), ensure_ascii=False)
    assert lucia.document not in stored
    assert lucia.phone not in stored
    assert lucia.name not in stored


@pytest.mark.parametrize("category", ["urgente", "", None, 3, ["reclamo"]])
def test_invalid_category_is_an_error_and_opens_no_ticket(retriever, db, category):
    session = Session()

    outcome = _escalate(session, db, retriever, category=category)

    assert outcome.is_error
    assert outcome.content == CATEGORY_ERROR
    assert "reclamo, sin_informacion, pedido_de_persona" in CATEGORY_ERROR
    assert _tickets(db) == []
    assert session.new_tickets == []


@pytest.mark.parametrize("reason", ["", "   ", None, 42])
def test_empty_reason_is_an_error_and_opens_no_ticket(retriever, db, reason):
    outcome = _escalate(Session(), db, retriever, reason=reason)

    assert outcome.is_error
    assert outcome.content == REASON_ERROR
    assert _tickets(db) == []


def test_a_second_escalation_returns_the_same_number(clients, retriever, db):
    session = _session(clients, "c-001")
    first = json.loads(_escalate(session, db, retriever).content)
    session.new_tickets.clear()  # what the core does when the next turn starts

    second = json.loads(_escalate(session, db, retriever, category="pedido_de_persona").content)

    assert second == {
        "ticket_number": first["ticket_number"],
        "already_created": True,
        "reason_added": True,
    }
    assert len(_tickets(db)) == 1
    assert session.new_tickets == []  # no new confirmation


def test_a_second_escalation_adds_its_reason_to_the_ticket(clients, retriever, db):
    # Observed with the real API: a second complaint (Netflix) got the existing
    # number and the model said it was "associated" to it, but it was stored nowhere.
    session = _session(clients, "c-001")
    _escalate(session, db, retriever, reason="Quiero hablar con una persona por una compra.")

    _escalate(session, db, retriever, reason="  No reconozco un cobro de Netflix de $10.000.  ")

    [(_, _, category, _, reason)] = _tickets(db)
    assert reason == (
        "Quiero hablar con una persona por una compra."
        + REASON_SEPARATOR
        + "No reconozco un cobro de Netflix de $10.000."
    )
    assert category == CATEGORY_COMPLAINT  # the ticket keeps its first category


def test_the_added_reason_is_masked(clients, retriever, db):
    session = _session(clients, "c-001")
    _escalate(session, db, retriever)

    _escalate(session, db, retriever, reason="Además, mi clave es Nimbo2024 y no me deja entrar.")

    [(_, _, _, _, reason)] = _tickets(db)
    assert "Nimbo2024" not in reason
    assert reason.endswith(
        REASON_SEPARATOR + "Además, mi clave es [CLAVE OCULTA] y no me deja entrar."
    )


def test_an_invalid_second_escalation_adds_nothing(clients, retriever, db):
    session = _session(clients, "c-001")
    _escalate(session, db, retriever)

    outcome = _escalate(session, db, retriever, reason="   ")

    assert outcome.is_error
    [(_, _, _, _, reason)] = _tickets(db)
    assert reason == "No me llegó una transferencia."


@pytest.mark.parametrize("command", ["/login +5493515550002", "/logout"])
def test_login_and_logout_forget_the_ticket(clients, retriever, db, command):
    session = _session(clients, "c-001")
    first = json.loads(_escalate(session, db, retriever).content)

    handle_command(session, command, clients)
    second = json.loads(_escalate(session, db, retriever).content)

    assert second["already_created"] is False
    assert second["ticket_number"] != first["ticket_number"]
    assert len(_tickets(db)) == 2


def test_open_ticket_uses_the_session_client_and_notes_every_number(clients, db):
    session = _session(clients, "c-002")

    first = open_ticket(session, db, category="reclamo", priority="alta", reason="Uno.")
    second = open_ticket(session, db, category="reclamo", priority="alta", reason="Dos.")

    assert session.new_tickets == [first, second]
    assert [row[1] for row in _tickets(db)] == ["c-002", "c-002"]
    # open_ticket is not the one-per-conversation rule: that is escalate_to_human's.
    assert session.ticket_number is None


# --- (8) report_unrecognized_movement: the movement and the client come from the code ---

# Lucía's movements: positions 0, 1 and 2 in clientes.json.
SUPERMARKET = "mov-c61357"
TRANSFER = "mov-e69c47"
ABROAD = "mov-49134d"
SALARY = "mov-ebbc9c"  # Martín's "Sueldo"


def _report(session, db, retriever, **tool_input):
    return run_tool(REPORT_UNRECOGNIZED_MOVEMENT, tool_input, session, retriever, db)


def _report_rows(db) -> list[tuple]:
    query = "SELECT number, client_id, category, priority, reason, details FROM tickets ORDER BY id"
    return db.execute(query).fetchall()


def test_report_opens_a_high_priority_ticket_with_the_movement_from_the_data(
    clients, retriever, db
):
    session = _session(clients, "c-001")

    outcome = _report(session, db, retriever, movement_id=ABROAD, reason="No estuve afuera.")

    assert not outcome.is_error
    result = json.loads(outcome.content)
    number = result["ticket_number"]
    assert result == {
        "ticket_number": number,
        "already_created": False,
        "movement": {
            "date": "25/11/2026",
            "description": "Compra en el exterior",
            "amount": "-USD 35,90",
        },
        "note": REPORT_NOTE,
    }
    [(stored, client_id, category, priority, reason, details)] = _report_rows(db)
    assert (stored, client_id, category, priority, reason) == (
        number,
        "c-001",
        CATEGORY_UNRECOGNIZED_MOVEMENT,
        PRIORITY_HIGH,
        "No estuve afuera.",
    )
    assert json.loads(details) == {
        "movement_id": ABROAD,
        "date": "2026-11-25",
        "description": "Compra en el exterior",
        "amount": "-35.90",
        "currency": "USD",
    }
    assert session.new_tickets == [number]  # one confirmation


def test_report_ignores_movement_data_client_and_priority_sent_by_the_llm(clients, retriever, db):
    session = _session(clients, "c-001")

    _report(
        session,
        db,
        retriever,
        movement_id=SUPERMARKET,
        amount="-1.00",
        description="Otra cosa",
        date="2020-01-01",
        currency="EUR",
        client_id="c-002",
        priority="normal",
        category="reclamo",
    )

    [(_, client_id, category, priority, _, details)] = _report_rows(db)
    assert client_id == "c-001"
    assert category == CATEGORY_UNRECOGNIZED_MOVEMENT
    assert priority == PRIORITY_HIGH
    assert json.loads(details) == {
        "movement_id": SUPERMARKET,
        "date": "2026-11-28",
        "description": "Supermercado La Esquina",
        "amount": "-45200.00",
        "currency": "ARS",
    }


@pytest.mark.parametrize("reason", [None, "", "   ", 3])
def test_report_without_a_usable_reason_stores_the_fixed_one(clients, retriever, db, reason):
    tool_input = {"movement_id": ABROAD} | ({} if reason is None else {"reason": reason})

    outcome = run_tool(
        REPORT_UNRECOGNIZED_MOVEMENT, tool_input, _session(clients, "c-001"), retriever, db
    )

    assert not outcome.is_error
    [(_, _, _, _, stored_reason, _)] = _report_rows(db)
    assert stored_reason == UNRECOGNIZED_MOVEMENT_REASON


def test_report_masks_the_reason(clients, retriever, db):
    _report(
        _session(clients, "c-001"),
        db,
        retriever,
        movement_id=ABROAD,
        reason="mi clave es Nimbo2024",
    )

    [(_, _, _, _, reason, _)] = _report_rows(db)
    assert "Nimbo2024" not in reason


@pytest.mark.parametrize(
    "movement_id",
    [SALARY, "mov-000000", "", "MOV-49134D", None, 3, ["mov-49134d"]],
)
def test_report_with_an_id_that_is_not_of_the_session_client_is_an_error(
    clients, retriever, db, movement_id
):
    session = _session(clients, "c-001")

    outcome = _report(session, db, retriever, movement_id=movement_id)

    assert outcome.is_error
    assert outcome.content == MOVEMENT_ERROR
    assert _report_rows(db) == []
    assert session.new_tickets == []


def test_report_without_movement_id_is_an_error(clients, retriever, db):
    outcome = _report(_session(clients, "c-001"), db, retriever)

    assert outcome.is_error
    assert _report_rows(db) == []


def test_report_note_tells_the_llm_not_to_escalate_the_same_movement():
    # Observed with the real API: "además quiero hablar con una persona por esa
    # compra" opened a separate escalation ticket for the reported movement.
    assert REPORT_NOTE == (
        "Este número ya lleva el caso a una persona del equipo; no uses escalate_to_human por "
        "este movimiento."
    )


def test_movement_error_tells_the_llm_what_to_do():
    assert "get_movements" in MOVEMENT_ERROR
    assert "escalate_to_human como reclamo" in MOVEMENT_ERROR


def test_martin_can_report_his_salary_a_positive_movement(clients, retriever, db):
    outcome = _report(_session(clients, "c-002"), db, retriever, movement_id=SALARY)

    assert not outcome.is_error
    [(_, client_id, _, _, _, details)] = _report_rows(db)
    assert client_id == "c-002"
    assert json.loads(details)["amount"] == "850000.00"


def test_the_same_movement_twice_gives_the_same_number_and_no_new_confirmation(
    clients, retriever, db
):
    session = _session(clients, "c-001")
    first = json.loads(_report(session, db, retriever, movement_id=ABROAD).content)
    session.new_tickets.clear()  # as at the start of the next turn

    second = json.loads(_report(session, db, retriever, movement_id=ABROAD).content)

    assert second["ticket_number"] == first["ticket_number"]
    assert second["already_created"] is True
    assert second["movement"] == first["movement"]
    assert second["note"] == REPORT_NOTE  # also when it already existed
    assert len(_report_rows(db)) == 1
    assert session.new_tickets == []


def test_the_same_movement_after_a_restart_gives_the_same_number(clients, retriever, tmp_path):
    first_run = connect(tmp_path / "nimbo.db")
    first = json.loads(
        _report(_session(clients, "c-001"), first_run, retriever, movement_id=ABROAD).content
    )
    first_run.close()

    # A new process: another connection and a new session for the same client.
    second_run = connect(tmp_path / "nimbo.db")
    session = _session(clients, "c-001")
    second = json.loads(_report(session, second_run, retriever, movement_id=ABROAD).content)
    rows = second_run.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    second_run.close()

    assert second == first | {"already_created": True}
    assert rows == 1
    assert session.new_tickets == []


def test_two_movements_give_two_tickets(clients, retriever, db):
    session = _session(clients, "c-001")

    first = json.loads(_report(session, db, retriever, movement_id=ABROAD).content)
    second = json.loads(_report(session, db, retriever, movement_id=SUPERMARKET).content)

    assert first["ticket_number"] != second["ticket_number"]
    assert len(_report_rows(db)) == 2
    assert session.new_tickets == [first["ticket_number"], second["ticket_number"]]


def test_the_same_movement_of_another_client_is_not_a_duplicate(clients, retriever, db):
    # Each client reports their own first movement: different ids, two tickets.
    _report(_session(clients, "c-001"), db, retriever, movement_id=SUPERMARKET)
    outcome = _report(_session(clients, "c-002"), db, retriever, movement_id="mov-d86a3e")

    assert json.loads(outcome.content)["already_created"] is False
    assert [row[1] for row in _report_rows(db)] == ["c-001", "c-002"]


def test_an_escalation_ticket_does_not_block_a_report_nor_the_other_way(clients, retriever, db):
    session = _session(clients, "c-001")
    escalation = json.loads(_escalate(session, db, retriever).content)

    report = json.loads(_report(session, db, retriever, movement_id=ABROAD).content)

    assert report["already_created"] is False
    assert report["ticket_number"] != escalation["ticket_number"]
    assert session.ticket_number == escalation["ticket_number"]  # still the escalation's


def test_a_report_does_not_count_as_the_escalation_ticket(clients, retriever, db):
    session = _session(clients, "c-001")
    _report(session, db, retriever, movement_id=ABROAD)

    escalation = json.loads(_escalate(session, db, retriever).content)

    assert escalation["already_created"] is False
    assert len(_report_rows(db)) == 2


def test_escalate_rejects_the_category_of_the_report(clients, retriever, db):
    outcome = _escalate(
        _session(clients, "c-001"), db, retriever, category="movimiento_no_reconocido"
    )

    assert outcome.is_error
    assert outcome.content == CATEGORY_ERROR
    assert _report_rows(db) == []


def test_report_without_a_client_is_not_offered_and_does_not_run(retriever, db):
    session = Session()

    outcome = _report(session, db, retriever, movement_id=ABROAD)

    assert REPORT_UNRECOGNIZED_MOVEMENT not in _names(session)
    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=REPORT_UNRECOGNIZED_MOVEMENT)
    assert _report_rows(db) == []
