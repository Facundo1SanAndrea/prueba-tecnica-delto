"""Tests for the tools the LLM can call, grouped by the guarantee each one checks."""

import datetime
import json
import re

import pytest
from fakes import FakeRetriever

from nimbo.clients import Client, load_clients
from nimbo.faq import KeywordRetriever
from nimbo.session import Session
from nimbo.tools import (
    CURRENCY_ERROR,
    GET_BALANCE,
    GET_MOVEMENTS,
    LIMIT_ERROR,
    NO_FAQ_RESULTS,
    NO_MOVEMENTS_NOTE,
    QUERY_ERROR,
    SEARCH_FAQ,
    UNAVAILABLE_TOOL_ERROR,
    format_date,
    run_tool,
    tool_definitions,
)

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
    outcome = run_tool(name, tool_input, session, retriever)
    assert not outcome.is_error, outcome.content
    return json.loads(outcome.content)


# --- (1) The client comes from the session; no tool has a client parameter ---

ALLOWED_PARAMETERS = {"query", "limit", "currency"}
CLIENT_LIKE = re.compile(r"client|id|phone|tel|dni|doc|name|nombre|user", re.IGNORECASE)


def test_no_tool_definition_has_a_client_parameter(clients):
    for tool in tool_definitions(_session(clients, "c-001")):
        parameters = set(tool["input_schema"].get("properties", {}))
        assert parameters <= ALLOWED_PARAMETERS, tool["name"]
        assert not any(CLIENT_LIKE.search(parameter) for parameter in parameters), tool["name"]
        assert not set(tool["input_schema"].get("required", [])) - ALLOWED_PARAMETERS


def test_account_tool_parameters_are_exactly_the_expected_ones(clients):
    tools = {tool["name"]: tool for tool in tool_definitions(_session(clients, "c-001"))}
    assert tools[GET_BALANCE]["input_schema"]["properties"] == {}
    assert set(tools[GET_MOVEMENTS]["input_schema"]["properties"]) == {"limit", "currency"}
    assert set(tools[SEARCH_FAQ]["input_schema"]["properties"]) == {"query"}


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


def test_without_a_client_only_search_faq_is_offered():
    assert _names(Session()) == [SEARCH_FAQ]


def test_with_a_client_the_three_tools_are_offered(clients):
    assert _names(_session(clients, "c-001")) == [SEARCH_FAQ, GET_BALANCE, GET_MOVEMENTS]


@pytest.mark.parametrize(
    ("name", "tool_input"),
    [(GET_BALANCE, {}), (GET_MOVEMENTS, {}), (GET_MOVEMENTS, {"limit": 3, "currency": "ARS"})],
)
def test_account_tool_without_a_client_is_an_error_and_does_not_run(retriever, name, tool_input):
    outcome = run_tool(name, tool_input, Session(), retriever)

    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=name)


@pytest.mark.parametrize("name", ["transfer_money", "get_client", "", "GET_BALANCE"])
def test_unknown_tool_is_an_error_even_with_a_client(clients, retriever, name):
    outcome = run_tool(name, {}, _session(clients, "c-001"), retriever)

    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=name)


def test_search_faq_runs_without_a_client(retriever):
    assert not run_tool(SEARCH_FAQ, {"query": "robo"}, Session(), retriever).is_error


# --- (3) Built from Account and Movement: never the DNI nor the phone ---


@pytest.mark.parametrize("client_id", ["c-001", "c-002", "c-003"])
def test_account_tools_never_contain_the_dni_nor_the_phone(clients, retriever, client_id):
    session = _session(clients, client_id)
    client = session.client
    assert client is not None
    phone_digits = client.phone.lstrip("+")

    for name, tool_input in [(GET_BALANCE, {}), (GET_MOVEMENTS, {"limit": 20})]:
        content = run_tool(name, tool_input, session, retriever).content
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
        assert set(movement) == {"date", "description", "amount"}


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
                "date": "28/11/2026",
                "description": "Supermercado La Esquina",
                "amount": "-$45.200,00",
            },
            {
                "date": "27/11/2026",
                "description": "Transferencia recibida - M. Gómez",
                "amount": "$120.000,00",
            },
            {"date": "25/11/2026", "description": "Compra en el exterior", "amount": "-USD 35,90"},
        ]
    }


@pytest.mark.parametrize("currency", ["usd", "USD", "Usd"])
def test_movements_filtered_by_currency(clients, retriever, currency):
    assert _run(GET_MOVEMENTS, {"currency": currency}, _session(clients, "c-001"), retriever) == {
        "movements": [
            {"date": "25/11/2026", "description": "Compra en el exterior", "amount": "-USD 35,90"}
        ]
    }


def test_results_keep_accents_readable(clients, retriever):
    content = run_tool(GET_MOVEMENTS, {}, _session(clients, "c-002"), retriever).content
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
    outcome = run_tool(GET_MOVEMENTS, {"limit": limit}, _session(clients, "c-001"), retriever)

    assert outcome.is_error
    assert outcome.content == LIMIT_ERROR
    assert "entre 1 y 20" in outcome.content


def test_invalid_limit_is_an_error_even_without_movements(clients, retriever):
    outcome = run_tool(GET_MOVEMENTS, {"limit": 50}, _session(clients, "c-003"), retriever)

    assert outcome.is_error
    assert outcome.content == LIMIT_ERROR


@pytest.mark.parametrize("currency", [5, ["USD"], True])
def test_invalid_currency_is_an_error(clients, retriever, currency):
    outcome = run_tool(GET_MOVEMENTS, {"currency": currency}, _session(clients, "c-001"), retriever)

    assert outcome.is_error
    assert outcome.content == CURRENCY_ERROR


# --- (6) search_faq: no score, and the fixed text when nothing matches ---


def test_search_faq_returns_source_title_and_text_without_score(retriever):
    outcome = run_tool(SEARCH_FAQ, {"query": "robo de tarjetas"}, Session(), retriever)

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
    outcome = run_tool(SEARCH_FAQ, {"query": "préstamo hipotecario"}, Session(), retriever)

    assert not outcome.is_error
    assert outcome.content == NO_FAQ_RESULTS


def test_no_results_text_tells_the_llm_what_to_do():
    assert "otras palabras" in NO_FAQ_RESULTS
    assert "no tenés esa información" in NO_FAQ_RESULTS
    assert "0800-555-6462" in NO_FAQ_RESULTS
    assert "persona del equipo de atención" in NO_FAQ_RESULTS


def test_search_faq_with_the_real_faq_finds_loss_or_theft():
    outcome = run_tool(SEARCH_FAQ, {"query": "robo de tarjeta"}, Session(), KeywordRetriever())

    titles = [section["title"] for section in json.loads(outcome.content)["sections"]]
    assert "Tarjetas > Pérdida o robo" in titles


@pytest.mark.parametrize("tool_input", [{}, {"query": None}, {"query": 5}])
def test_search_faq_without_a_text_query_is_an_error(retriever, tool_input):
    outcome = run_tool(SEARCH_FAQ, tool_input, Session(), retriever)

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
    outcome = run_tool(GET_MOVEMENTS, tool_input, _session(clients, client_id), retriever)

    assert not outcome.is_error
    assert json.loads(outcome.content) == {"movements": [], "note": NO_MOVEMENTS_NOTE}
    assert NO_MOVEMENTS_NOTE == "No hay movimientos para mostrar."
