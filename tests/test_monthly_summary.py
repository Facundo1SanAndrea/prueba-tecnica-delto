"""Monthly summary: exact totals per currency, largest expense and available months."""

import dataclasses
import datetime
from decimal import Decimal

import pytest

from nimbo.clients import (
    Client,
    CurrencySummary,
    Movement,
    available_months,
    format_amount,
    load_clients,
    monthly_summary,
)
from nimbo.config import DATA_DIR_ENV_VAR


@pytest.fixture
def clients(monkeypatch: pytest.MonkeyPatch) -> dict[str, Client]:
    """The real clients from data/clientes.json, by id."""
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    return {client.id: client for client in load_clients()}


def _by_description(client: Client, description: str) -> Movement:
    return next(m for m in client.movements if m.description == description)


def _mov(
    date: datetime.date, amount: str, currency: str = "ARS", description: str = "x"
) -> Movement:
    return Movement(date, currency, description, Decimal(amount), f"mov-{description}")


def _client_with(*movements: Movement) -> Client:
    return Client(
        id="t-001",
        name="Cliente de Prueba",
        document="11111111",
        phone="+5491100000000",
        accounts=(),
        movements=movements,
    )


NOV_5 = datetime.date(2026, 11, 5)
NOV_9 = datetime.date(2026, 11, 9)


# --- Real clients ---


def test_lucia_november_keeps_ars_and_usd_apart(clients: dict[str, Client]) -> None:
    lucia = clients["c-001"]

    assert monthly_summary(lucia, 2026, 11) == [
        CurrencySummary(
            currency="ARS",
            income=Decimal("120000.00"),
            expenses=Decimal("45200.00"),
            net=Decimal("74800.00"),
            movements=2,
            largest_expense=_by_description(lucia, "Supermercado La Esquina"),
        ),
        CurrencySummary(
            currency="USD",
            income=Decimal("0"),
            expenses=Decimal("35.90"),
            net=Decimal("-35.90"),
            movements=1,
            largest_expense=_by_description(lucia, "Compra en el exterior"),
        ),
    ]


def test_lucia_november_formatted_as_in_the_spec(clients: dict[str, Client]) -> None:
    ars, usd = monthly_summary(clients["c-001"], 2026, 11)

    assert [format_amount(v, "ARS") for v in (ars.income, ars.expenses, ars.net)] == [
        "$120.000,00",
        "$45.200,00",
        "$74.800,00",
    ]
    assert [format_amount(v, "USD") for v in (usd.income, usd.expenses, usd.net)] == [
        "USD 0,00",
        "USD 35,90",
        "-USD 35,90",
    ]


def test_martin_positive_net_with_a_negative_balance(clients: dict[str, Client]) -> None:
    martin = clients["c-002"]
    assert martin.accounts[0].balance < 0  # the edge case this test is about

    [ars] = monthly_summary(martin, 2026, 11)

    assert (ars.income, ars.expenses, ars.net, ars.movements) == (
        Decimal("850000.00"),
        Decimal("32000.00"),
        Decimal("818000.00"),
        2,
    )
    assert ars.largest_expense == _by_description(martin, "Débito automático - Luz")
    # The summary never carries the account balance.
    assert {f.name for f in dataclasses.fields(ars)} == {
        "currency",
        "income",
        "expenses",
        "net",
        "movements",
        "largest_expense",
    }


def test_ana_has_no_summary_and_no_months(clients: dict[str, Client]) -> None:
    ana = clients["c-003"]

    assert monthly_summary(ana, 2026, 11) == []
    assert available_months(ana) == []


@pytest.mark.parametrize(("year", "month"), [(2026, 12), (2026, 10), (2025, 11), (2027, 11)])
def test_month_without_movements_is_empty(
    clients: dict[str, Client], year: int, month: int
) -> None:
    # 2025-11 and 2027-11: same month number, another year.
    assert monthly_summary(clients["c-001"], year, month) == []


def test_lucia_available_months(clients: dict[str, Client]) -> None:
    assert available_months(clients["c-001"]) == [(2026, 11)]


# --- Exact sums and rounding ---


def test_cents_are_rounded_once_after_summing() -> None:
    client = _client_with(
        _mov(NOV_5, "-0.005", description="a"), _mov(NOV_9, "-0.005", description="b")
    )

    [ars] = monthly_summary(client, 2026, 11)

    assert ars.expenses == Decimal("0.010")
    assert format_amount(ars.expenses, "ARS") == "$0,01"  # not $0,02
    assert format_amount(ars.net, "ARS") == "-$0,01"


def test_sums_are_exact_decimals() -> None:
    # 0.1 + 0.2 is 0.30000000000000004 in float.
    client = _client_with(
        _mov(NOV_5, "0.10", description="a"),
        _mov(NOV_9, "0.20", description="b"),
        _mov(NOV_9, "-0.10", description="c"),
        _mov(NOV_9, "-0.20", description="d"),
    )

    [ars] = monthly_summary(client, 2026, 11)

    assert (ars.income, ars.expenses, ars.net) == (
        Decimal("0.30"),
        Decimal("0.30"),
        Decimal("0.00"),
    )
    assert str(ars.income) == "0.30"  # exact digits, not a float turned back into text


# --- Largest expense ---


def test_largest_expense_is_the_most_negative_even_if_older() -> None:
    big_old = _mov(datetime.date(2026, 11, 1), "-500", description="big old")
    small_new = _mov(datetime.date(2026, 11, 20), "-100", description="small new")
    income = _mov(NOV_9, "9000", description="income")
    client = _client_with(small_new, big_old, income)

    [ars] = monthly_summary(client, 2026, 11)

    assert ars.largest_expense == big_old


def test_tie_on_amount_the_most_recent_wins() -> None:
    # The newer one is second in the file: "first in the file" would pick the older.
    older = _mov(NOV_5, "-100", description="older")
    newer = _mov(NOV_9, "-100", description="newer")
    client = _client_with(older, newer)

    [ars] = monthly_summary(client, 2026, 11)

    assert ars.largest_expense == newer


def test_tie_on_amount_and_date_the_first_in_the_file_wins() -> None:
    # Descriptions in reverse order: a tie-break by description would pick the second.
    first = _mov(NOV_5, "-100", description="B first")
    second = _mov(NOV_5, "-100", description="A second")
    client = _client_with(first, second)

    [ars] = monthly_summary(client, 2026, 11)

    assert ars.largest_expense == first


def test_currency_with_only_income_has_no_largest_expense() -> None:
    ars_expense = _mov(NOV_5, "-50", "ARS", "ars expense")
    client = _client_with(ars_expense, _mov(NOV_9, "10", "USD", "usd income"))

    ars, usd = monthly_summary(client, 2026, 11)

    assert ars.largest_expense == ars_expense
    assert (usd.income, usd.expenses, usd.net, usd.movements) == (
        Decimal("10"),
        Decimal("0"),
        Decimal("10"),
        1,
    )
    assert usd.largest_expense is None


# --- Currencies ---


def test_currency_in_lowercase_is_the_same_currency() -> None:
    client = _client_with(
        _mov(NOV_5, "-1.50", "usd", "lower"), _mov(NOV_9, "-2.25", "USD", "upper")
    )

    assert monthly_summary(client, 2026, 11) == [
        CurrencySummary(
            currency="USD",
            income=Decimal("0"),
            expenses=Decimal("3.75"),
            net=Decimal("-3.75"),
            movements=2,
            largest_expense=client.movements[1],
        )
    ]


def test_currencies_come_in_alphabetical_order() -> None:
    client = _client_with(
        _mov(NOV_5, "-1", "USD", "usd"),
        _mov(NOV_5, "-1", "EUR", "eur"),
        _mov(NOV_5, "-1", "ARS", "ars"),
    )

    assert [s.currency for s in monthly_summary(client, 2026, 11)] == ["ARS", "EUR", "USD"]


# --- Available months ---


def test_available_months_most_recent_first_without_repeats() -> None:
    client = _client_with(
        _mov(datetime.date(2026, 1, 3), "-1", description="a"),
        _mov(datetime.date(2026, 11, 2), "-1", description="b"),
        _mov(datetime.date(2025, 12, 31), "-1", description="c"),
        _mov(datetime.date(2026, 11, 28), "-1", description="d"),
    )

    assert available_months(client) == [(2026, 11), (2026, 1), (2025, 12)]
