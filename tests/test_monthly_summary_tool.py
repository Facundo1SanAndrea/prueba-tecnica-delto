"""The get_monthly_summary tool: its JSON, the month it resolves, validation and metrics."""

import datetime
import json
from decimal import Decimal

import pytest
from fakes import FakeLLM, FakeRetriever, text_response, tool_use_response

from nimbo.agent import Assistant, handle_message
from nimbo.clients import Client, Movement, load_clients
from nimbo.metrics import LABEL_ERROR, LABEL_NO_RESULTS, LABEL_OK
from nimbo.session import Session
from nimbo.tickets import connect
from nimbo.tools import (
    GET_MONTHLY_SUMMARY,
    MONTH_ERROR,
    NO_SUMMARY_NOTE,
    TOOL_NAMES,
    UNAVAILABLE_TOOL_ERROR,
    ToolOutcome,
    run_tool,
    tool_definitions,
)

DECEMBER_9 = datetime.date(2026, 12, 9)
JANUARY_15 = datetime.date(2027, 1, 15)
NOVEMBER = {"code": "2026-11", "name": "noviembre de 2026"}
DECEMBER = {"code": "2026-12", "name": "diciembre de 2026"}


@pytest.fixture(scope="module")
def clients() -> list[Client]:
    return load_clients()


def _session(clients: list[Client], client_id: str | None) -> Session:
    if client_id is None:
        return Session()
    return Session(client=next(c for c in clients if c.id == client_id))


def _outcome(session: Session, tool_input: dict, day: datetime.date = DECEMBER_9) -> ToolOutcome:
    retriever = FakeRetriever([])
    return run_tool(
        GET_MONTHLY_SUMMARY, tool_input, session, retriever, connect(":memory:"), lambda: day
    )


def _summary(
    clients: list[Client], client_id: str, month: object, day: datetime.date = DECEMBER_9
) -> dict:
    outcome = _outcome(_session(clients, client_id), {"month": month}, day)
    assert not outcome.is_error, outcome.content
    return json.loads(outcome.content)


# --- The JSON the LLM gets ---


LUCIA_NOVEMBER = {
    "month": NOVEMBER,
    "currencies": [
        {
            "currency": "ARS",
            "income": "$120.000,00",
            "expenses": "$45.200,00",
            "net": "$74.800,00",
            "movements": 2,
            "largest_expense": {
                "date": "28/11/2026",
                "description": "Supermercado La Esquina",
                "amount": "$45.200,00",
            },
        },
        {
            "currency": "USD",
            "income": "USD 0,00",
            "expenses": "USD 35,90",
            "net": "-USD 35,90",
            "movements": 1,
            "largest_expense": {
                "date": "25/11/2026",
                "description": "Compra en el exterior",
                "amount": "USD 35,90",
            },
        },
    ],
    "available_months": [NOVEMBER],
}


def test_lucia_november_exact_json(clients):
    assert _summary(clients, "c-001", "2026-11") == LUCIA_NOVEMBER


def test_martin_november_exact_json_without_the_balance(clients):
    result = _summary(clients, "c-002", "2026-11")

    assert result == {
        "month": NOVEMBER,
        "currencies": [
            {
                "currency": "ARS",
                "income": "$850.000,00",
                "expenses": "$32.000,00",
                "net": "$818.000,00",
                "movements": 2,
                "largest_expense": {
                    "date": "30/11/2026",
                    "description": "Débito automático - Luz",
                    "amount": "$32.000,00",
                },
            }
        ],
        "available_months": [NOVEMBER],
    }
    assert "18.500" not in json.dumps(result, ensure_ascii=False)  # Martín's balance


def test_amounts_are_text_never_numbers(clients):
    # The only number is the count of movements: nothing the LLM could add up as money.
    for currency in _summary(clients, "c-001", "2026-11")["currencies"]:
        assert all(isinstance(currency[key], str) for key in ("income", "expenses", "net"))
        assert all(isinstance(value, str) for value in currency["largest_expense"].values())


def test_currency_with_only_income_shows_zero_expenses_without_a_minus_sign():
    # Without expenses the sum is -Decimal(0), which is Decimal("-0"): it must
    # never reach the LLM as "-USD 0,00".
    client = Client(
        id="t-001",
        name="Cliente de Prueba",
        document="11111111",
        phone="+5491100000000",
        accounts=(),
        movements=(
            Movement(datetime.date(2026, 11, 3), "USD", "Cobro", Decimal("10.50"), "mov-a"),
            Movement(datetime.date(2026, 11, 7), "USD", "Reintegro", Decimal("4.25"), "mov-b"),
        ),
    )

    outcome = _outcome(Session(client=client), {"month": "2026-11"})

    assert json.loads(outcome.content)["currencies"] == [
        {
            "currency": "USD",
            "income": "USD 14,75",
            "expenses": "USD 0,00",
            "net": "USD 14,75",
            "movements": 2,
            "largest_expense": None,
        }
    ]


def test_accents_are_kept_readable(clients):
    outcome = _outcome(_session(clients, "c-002"), {"month": "2026-11"})

    assert "Débito automático" in outcome.content


# --- The month: relative values resolved with the system date ---


@pytest.mark.parametrize(
    ("month", "day", "expected"),
    [
        ("actual", DECEMBER_9, DECEMBER),
        ("anterior", DECEMBER_9, NOVEMBER),
        ("anterior", JANUARY_15, DECEMBER),  # the January edge: the year goes back too
        ("actual", JANUARY_15, {"code": "2027-01", "name": "enero de 2027"}),
        ("ACTUAL", DECEMBER_9, DECEMBER),
        ("Anterior", DECEMBER_9, NOVEMBER),
    ],
)
def test_relative_months_use_the_system_date(clients, month, day, expected):
    assert _summary(clients, "c-001", month, day)["month"] == expected


def test_previous_month_in_december_is_the_november_summary(clients):
    assert _summary(clients, "c-001", "anterior", DECEMBER_9) == LUCIA_NOVEMBER


def test_current_month_in_december_is_empty_and_offers_november(clients):
    outcome = _outcome(_session(clients, "c-001"), {"month": "actual"})

    assert outcome.label == LABEL_NO_RESULTS
    assert not outcome.is_error
    assert json.loads(outcome.content) == {
        "month": DECEMBER,
        "currencies": [],
        "available_months": [NOVEMBER],
        "note": NO_SUMMARY_NOTE,
    }


def test_ana_has_no_movements_and_no_months(clients):
    outcome = _outcome(_session(clients, "c-003"), {"month": "2026-11"})

    assert outcome.label == LABEL_NO_RESULTS
    assert json.loads(outcome.content) == {
        "month": NOVEMBER,
        "currencies": [],
        "available_months": [],
        "note": NO_SUMMARY_NOTE,
    }


@pytest.mark.parametrize("month", ["2030-05", "1999-11", "2025-11"])
def test_future_or_old_month_is_empty_not_an_error(clients, month):
    outcome = _outcome(_session(clients, "c-001"), {"month": month})

    assert not outcome.is_error
    assert outcome.label == LABEL_NO_RESULTS
    assert json.loads(outcome.content)["currencies"] == []


def test_month_names_cover_the_whole_year(clients):
    names = [
        _summary(clients, "c-003", f"2026-{month:02d}")["month"]["name"] for month in range(1, 13)
    ]

    assert names == [
        "enero de 2026",
        "febrero de 2026",
        "marzo de 2026",
        "abril de 2026",
        "mayo de 2026",
        "junio de 2026",
        "julio de 2026",
        "agosto de 2026",
        "septiembre de 2026",
        "octubre de 2026",
        "noviembre de 2026",
        "diciembre de 2026",
    ]


# --- Invalid months ---


@pytest.mark.parametrize(
    "tool_input",
    [
        {"month": "2026-13"},
        {"month": "2026-00"},
        {"month": "2026-1"},
        {"month": "11-2026"},
        {"month": "noviembre"},
        {"month": "２０２６-11"},  # full-width digits
        {"month": "2026-11\n"},
        {"month": " 2026-11"},
        {"month": "actual "},
        {"month": ""},
        {"month": 202611},
        {"month": True},
        {"month": None},
        {},
    ],
)
def test_invalid_month_is_an_error_without_amounts(clients, tool_input):
    outcome = _outcome(_session(clients, "c-001"), tool_input)

    assert outcome.is_error
    assert outcome.content == MONTH_ERROR
    assert outcome.metric_label == LABEL_ERROR


# --- Only with an identified client, and always that client ---


def test_without_a_client_it_is_not_offered_and_does_not_run(clients):
    session = Session()

    outcome = _outcome(session, {"month": "2026-11"})

    assert GET_MONTHLY_SUMMARY not in [tool["name"] for tool in tool_definitions(session)]
    assert outcome.is_error
    assert outcome.content == UNAVAILABLE_TOOL_ERROR.format(name=GET_MONTHLY_SUMMARY)


def test_a_client_in_the_input_is_ignored(clients):
    smuggled = {"month": "2026-11", "client_id": "c-002", "phone": "+5493515550002"}

    outcome = _outcome(_session(clients, "c-001"), smuggled)

    assert json.loads(outcome.content) == LUCIA_NOVEMBER


# --- Metrics ---


def test_labels(clients):
    lucia = _session(clients, "c-001")

    assert _outcome(lucia, {"month": "2026-11"}).metric_label == LABEL_OK
    assert _outcome(lucia, {"month": "actual"}).metric_label == LABEL_NO_RESULTS
    assert _outcome(lucia, {"month": "2026-13"}).metric_label == LABEL_ERROR


def test_tool_names_are_exactly_the_tools_offered_with_a_client(clients):
    offered = {tool["name"] for tool in tool_definitions(_session(clients, "c-001"))}

    assert GET_MONTHLY_SUMMARY in TOOL_NAMES
    assert offered == TOOL_NAMES


def _assistant(llm: FakeLLM, clients: list[Client], day: datetime.date) -> Assistant:
    return Assistant(
        llm=llm,
        retriever=FakeRetriever([]),
        clients=clients,
        db=connect(":memory:"),
        today=lambda: day,
    )


def _ask_summary(clients, month: str, day: datetime.date) -> tuple[Assistant, FakeLLM]:
    llm = FakeLLM(
        [
            tool_use_response((GET_MONTHLY_SUMMARY, {"month": month})),
            text_response("Este es tu resumen."),
        ]
    )
    assistant = _assistant(llm, clients, day)
    handle_message(assistant, _session(clients, "c-001"), "¿cómo vengo este mes?")
    return assistant, llm


def _turn_rows(assistant: Assistant) -> tuple[list, list]:
    db = assistant.db
    turns = db.execute("SELECT outcome FROM turns").fetchall()
    events = db.execute("SELECT kind, value, label FROM turn_events").fetchall()
    return turns, events


def test_a_summary_turn_is_con_datos(clients):
    assistant, _ = _ask_summary(clients, "2026-11", DECEMBER_9)

    assert _turn_rows(assistant) == (
        [("con_datos",)],
        [("tool", GET_MONTHLY_SUMMARY, LABEL_OK)],
    )


def test_an_empty_summary_turn_is_sin_informacion(clients):
    assistant, _ = _ask_summary(clients, "actual", DECEMBER_9)

    assert _turn_rows(assistant) == (
        [("sin_informacion",)],
        [("tool", GET_MONTHLY_SUMMARY, LABEL_NO_RESULTS)],
    )


def test_end_to_end_the_previous_month_uses_the_assistant_date(clients):
    # A day far from the real date: with datetime.date.today instead of
    # assistant.today, "anterior" would never be February 2031. This fails
    # whenever run_turn stops passing assistant.today to run_tool.
    _, llm = _ask_summary(clients, "anterior", datetime.date(2031, 3, 15))

    [result] = llm.requests[1]["messages"][-1]["content"]
    assert result["type"] == "tool_result"
    assert not result["is_error"]
    assert json.loads(result["content"]) == {
        "month": {"code": "2031-02", "name": "febrero de 2031"},
        "currencies": [],
        "available_months": [NOVEMBER],
        "note": NO_SUMMARY_NOTE,
    }
