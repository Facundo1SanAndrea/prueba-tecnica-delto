import dataclasses
import datetime
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from nimbo.clients import (
    ACCOUNT_TYPE_LABELS,
    Account,
    Client,
    Movement,
    find_client_by_phone,
    find_movement,
    format_amount,
    get_movements,
    load_clients,
    movement_id,
)
from nimbo.config import DATA_DIR_ENV_VAR, PROJECT_ROOT

REAL_CLIENTS_FILE = PROJECT_ROOT / "data" / "clientes.json"


@pytest.fixture
def clients(monkeypatch: pytest.MonkeyPatch) -> dict[str, Client]:
    """The real clients from data/clientes.json, by id."""
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    return {client.id: client for client in load_clients()}


def test_loads_the_three_clients_of_the_material(clients: dict[str, Client]) -> None:
    assert sorted(clients) == ["c-001", "c-002", "c-003"]
    assert clients["c-001"].name == "Lucía Ferreyra"


def test_balances_are_exact_decimals(clients: dict[str, Client]) -> None:
    balance = clients["c-001"].accounts[0].balance

    assert isinstance(balance, Decimal)
    assert balance == Decimal("254300.50")
    # Read from the JSON text, not through float: a float would turn the
    # literal 254300.50 into 254300.5 and lose the trailing zero.
    assert str(balance) == "254300.50"


def test_zero_balance_is_also_a_decimal(clients: dict[str, Client]) -> None:
    # In the JSON, Ana's balance is written as 0 (an int, not a float).
    balance = clients["c-003"].accounts[0].balance

    assert isinstance(balance, Decimal)
    assert balance == 0


@pytest.mark.parametrize(
    ("client_id", "expected"),
    [
        # Lucía: one account per currency, in the file order
        ("c-001", [("caja_ahorro", "ARS", "254300.50"), ("caja_ahorro", "USD", "1200.00")]),
        # Martín: negative balance
        ("c-002", [("cuenta_corriente", "ARS", "-18500.00")]),
        # Ana: zero balance, written as 0 in the JSON
        ("c-003", [("caja_ahorro", "ARS", "0")]),
    ],
)
def test_accounts_of_each_client(
    clients: dict[str, Client], client_id: str, expected: list[tuple[str, str, str]]
) -> None:
    accounts = clients[client_id].accounts

    # The whole tuple is compared: a missing, extra or reordered account fails.
    assert accounts == tuple(Account(kind, currency, Decimal(b)) for kind, currency, b in expected)
    # Equality alone would accept a float (254300.5 == Decimal("254300.50") is True),
    # so also check the type and the exact text of each balance.
    assert all(isinstance(account.balance, Decimal) for account in accounts)
    assert [str(account.balance) for account in accounts] == [b for _, _, b in expected]


def test_movement_amounts_are_decimals_and_dates_are_dates(clients: dict[str, Client]) -> None:
    movement = clients["c-001"].movements[0]

    assert movement.date == datetime.date(2026, 11, 28)
    assert isinstance(movement.amount, Decimal)
    assert movement.amount == Decimal("-45200.00")


def test_account_labels(clients: dict[str, Client]) -> None:
    assert clients["c-001"].accounts[0].label == "Caja de ahorro"
    assert clients["c-002"].accounts[0].label == "Cuenta corriente"


def test_every_account_type_in_the_data_has_a_label() -> None:
    # Read the raw JSON on purpose: a new account type in the data must fail
    # here instead of being silently humanized for the client.
    raw_clients = json.loads(REAL_CLIENTS_FILE.read_text(encoding="utf-8"))
    types_in_data = {account["tipo"] for client in raw_clients for account in client["cuentas"]}

    assert types_in_data <= set(ACCOUNT_TYPE_LABELS)


def test_unknown_account_type_is_humanized() -> None:
    account = Account(type="plazo_fijo", currency="ARS", balance=Decimal("0"))

    assert account.label == "Plazo fijo"


def test_client_data_is_immutable(clients: dict[str, Client]) -> None:
    client = clients["c-001"]

    with pytest.raises(dataclasses.FrozenInstanceError):
        client.name = "Otra persona"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        client.accounts[0].balance = Decimal("999999")  # type: ignore[misc]


def test_data_dir_env_var_loads_other_clients(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_client = {
        "id": "t-001",
        "nombre": "Cliente de Prueba",
        "documento": "11111111",
        "telefono": "+5491100000000",
        "cuentas": [{"tipo": "caja_ahorro", "moneda": "ARS", "saldo": 10.5}],
        "movimientos": [],
    }
    (tmp_path / "clientes.json").write_text(json.dumps([custom_client]), encoding="utf-8")
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(tmp_path))

    loaded = load_clients()

    assert [client.id for client in loaded] == ["t-001"]
    assert loaded[0].accounts[0].balance == Decimal("10.5")


# --- Identification by phone ---


@pytest.mark.parametrize(
    ("phone", "client_id"),
    [("+5491155550001", "c-001"), ("+5493515550002", "c-002"), ("+5492615550003", "c-003")],
)
def test_find_by_exact_phone(clients: dict[str, Client], phone: str, client_id: str) -> None:
    found = find_client_by_phone(clients.values(), phone)

    assert found is not None
    assert found.id == client_id


def test_find_ignores_spaces_dashes_and_parentheses(clients: dict[str, Client]) -> None:
    found = find_client_by_phone(clients.values(), "+54 9 (11) 5555-0001")

    assert found is not None
    assert found.id == "c-001"


def test_stored_phone_is_normalized_too() -> None:
    # The JSON phones are already clean, so build a client whose stored phone
    # has separators: the comparison must normalize both sides.
    client = Client(
        id="t-001",
        name="Cliente de Prueba",
        document="11111111",
        phone="+54 9 11 0000-0000",
        accounts=(),
        movements=(),
    )

    assert find_client_by_phone([client], "+5491100000000") == client


@pytest.mark.parametrize(
    "phone",
    [
        "+5491100000000",  # nobody has this number
        "5491155550001",  # Lucía's number without the leading +
        "+549115555",  # only a prefix of Lucía's number
        "",
    ],
)
def test_phone_without_exact_match_returns_none(clients: dict[str, Client], phone: str) -> None:
    assert find_client_by_phone(clients.values(), phone) is None


# --- Recent movements ---


def _client_with_movements(days: list[int]) -> Client:
    """A test client with one ARS movement per day of November 2026, in the given order."""
    movements = tuple(
        Movement(
            date=datetime.date(2026, 11, day),
            currency="ARS",
            description=f"day {day}",
            amount=Decimal("-100.00"),
            id=movement_id("t-001", position),
        )
        for position, day in enumerate(days)
    )
    return Client(
        id="t-001",
        name="Cliente de Prueba",
        document="11111111",
        phone="+5491100000000",
        accounts=(),
        movements=movements,
    )


def _days(movements: list[Movement]) -> list[int]:
    return [m.date.day for m in movements]


UNORDERED_DAYS = [3, 7, 1, 6, 2, 5, 4]


def test_default_is_the_five_most_recent_newest_first() -> None:
    client = _client_with_movements(UNORDERED_DAYS)

    assert _days(get_movements(client)) == [7, 6, 5, 4, 3]


def test_limit_one_and_twenty_are_accepted() -> None:
    client = _client_with_movements(UNORDERED_DAYS)

    assert _days(get_movements(client, limit=1)) == [7]
    assert _days(get_movements(client, limit=20)) == [7, 6, 5, 4, 3, 2, 1]


def test_movements_on_the_same_date_keep_the_file_order() -> None:
    same_day = datetime.date(2026, 11, 5)
    # Descriptions in ascending order on purpose: any tie-break other than the
    # file order (by description, by amount...) would swap these two.
    first = Movement(same_day, "ARS", "A - first in the file", Decimal("-2.00"), "mov-a")
    second = Movement(same_day, "ARS", "B - second in the file", Decimal("-1.00"), "mov-b")
    newest = Movement(datetime.date(2026, 11, 9), "ARS", "newest", Decimal("-3.00"), "mov-c")
    client = dataclasses.replace(_client_with_movements([]), movements=(first, second, newest))

    assert get_movements(client) == [newest, first, second]


def test_client_without_movements_gets_an_empty_list(clients: dict[str, Client]) -> None:
    assert get_movements(clients["c-003"]) == []


def test_filter_by_currency(clients: dict[str, Client]) -> None:
    result = get_movements(clients["c-001"], currency="USD")

    assert [(m.description, m.amount) for m in result] == [
        ("Compra en el exterior", Decimal("-35.90"))
    ]


def test_currency_filter_ignores_case(clients: dict[str, Client]) -> None:
    lucia = clients["c-001"]

    assert get_movements(lucia, currency="usd") == get_movements(lucia, currency="USD")


def test_currency_the_client_does_not_have_gives_an_empty_list(
    clients: dict[str, Client],
) -> None:
    assert get_movements(clients["c-001"], currency="EUR") == []


def _movement(day: int, currency: str) -> Movement:
    return Movement(
        datetime.date(2026, 11, day),
        currency,
        f"{currency} day {day}",
        Decimal("-1"),
        f"mov-{currency.lower()}{day}",
    )


def _client_with(*movements: Movement) -> Client:
    return dataclasses.replace(_client_with_movements([]), movements=movements)


def test_limit_is_applied_after_the_currency_filter() -> None:
    # 6 recent ARS movements and one older USD movement, last in the file.
    # Cutting to the default 5 before filtering would leave no USD at all.
    old_usd = _movement(1, "USD")
    client = _client_with(*(_movement(day, "ARS") for day in range(10, 16)), old_usd)

    assert get_movements(client, currency="USD") == [old_usd]


def test_limit_counts_only_movements_in_the_filtered_currency() -> None:
    usd_5, usd_7, usd_3 = _movement(5, "USD"), _movement(7, "USD"), _movement(3, "USD")
    # Two newer ARS movements first: they must not use up the limit.
    client = _client_with(_movement(20, "ARS"), _movement(21, "ARS"), usd_5, usd_7, usd_3)

    assert get_movements(client, limit=2, currency="USD") == [usd_7, usd_5]


@pytest.mark.parametrize("limit", [0, 21, -1])
@pytest.mark.parametrize("client_id", ["c-001", "c-003"])  # c-003 has no movements
def test_limit_out_of_range_raises_a_clear_error(
    clients: dict[str, Client], client_id: str, limit: int
) -> None:
    with pytest.raises(ValueError, match="between 1 and 20"):
        get_movements(clients[client_id], limit=limit)


def test_accounts_and_movements_never_carry_the_dni(clients: dict[str, Client]) -> None:
    assert "document" not in {f.name for f in dataclasses.fields(Account)}
    assert "document" not in {f.name for f in dataclasses.fields(Movement)}
    for client in clients.values():
        for item in [*client.accounts, *get_movements(client, limit=20)]:
            assert client.document not in repr(item)


# --- Movement identifiers ---

MOVEMENT_ID_SHAPE = re.compile(r"mov-[0-9a-f]{6}")


def test_movement_id_is_a_fixed_sha256_value() -> None:
    # Pinned values: hashlib gives the same on every run. Python's hash() of a
    # str changes between runs (PYTHONHASHSEED), and the tickets compare
    # identifiers stored by earlier runs (add-unrecognized-movement).
    assert movement_id("c-001", 0) == "mov-c61357"
    assert movement_id("c-002", 0) == "mov-d86a3e"


def test_loaded_movements_get_the_id_of_their_client_and_position(
    clients: dict[str, Client],
) -> None:
    lucia = clients["c-001"]

    # The first movement in the file: Supermercado La Esquina.
    assert lucia.movements[0].description == "Supermercado La Esquina"
    assert lucia.movements[0].id == "mov-c61357"
    assert [m.id for m in lucia.movements] == [movement_id("c-001", i) for i in range(3)]


def test_movement_ids_have_the_expected_shape_and_never_repeat(
    clients: dict[str, Client],
) -> None:
    ids = [m.id for client in clients.values() for m in client.movements]

    assert len(ids) == 5
    assert all(MOVEMENT_ID_SHAPE.fullmatch(i) for i in ids)
    assert len(set(ids)) == len(ids)  # also between clients


def test_the_same_position_gives_different_ids_for_different_clients() -> None:
    assert movement_id("c-001", 0) != movement_id("c-002", 0)
    assert movement_id("c-001", 0) != movement_id("c-001", 1)


def test_movement_id_does_not_depend_on_filter_or_limit(clients: dict[str, Client]) -> None:
    lucia = clients["c-001"]
    by_description = {m.description: m.id for m in get_movements(lucia)}

    [usd] = get_movements(lucia, currency="USD")
    [newest] = get_movements(lucia, limit=1)
    assert usd.id == by_description["Compra en el exterior"]
    assert newest.id == by_description["Supermercado La Esquina"]


def test_find_movement_finds_a_movement_of_the_client(clients: dict[str, Client]) -> None:
    lucia = clients["c-001"]

    found = find_movement(lucia, "mov-c61357")

    assert found is lucia.movements[0]


@pytest.mark.parametrize("wanted", ["mov-000000", "", "MOV-C61357", "mov-c61357 "])
def test_find_movement_returns_none_for_an_unknown_id(
    clients: dict[str, Client], wanted: str
) -> None:
    assert find_movement(clients["c-001"], wanted) is None


def test_find_movement_never_finds_a_movement_of_another_client(
    clients: dict[str, Client],
) -> None:
    lucia, martin = clients["c-001"], clients["c-002"]

    for movement in martin.movements:
        assert find_movement(lucia, movement.id) is None
        assert find_movement(martin, movement.id) is movement
    # Ana Paz has no movements: nothing is found, not even Lucía's.
    assert find_movement(clients["c-003"], "mov-c61357") is None


# --- Amount formatting ---


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        # Amounts from the real data
        ("254300.50", "ARS", "$254.300,50"),
        ("1200.00", "USD", "USD 1.200,00"),
        ("-18500.00", "ARS", "-$18.500,00"),
        ("-35.90", "USD", "-USD 35,90"),
        ("0", "ARS", "$0,00"),
        # Thousands separator
        ("999.99", "ARS", "$999,99"),
        ("1000", "ARS", "$1.000,00"),
        ("1234567.89", "ARS", "$1.234.567,89"),
        # Always two decimals
        ("10", "USD", "USD 10,00"),
        ("10.5", "ARS", "$10,50"),
        # Rounding half up, away from zero on a tie
        ("10.005", "ARS", "$10,01"),
        ("-10.005", "ARS", "-$10,01"),
        ("10.004", "ARS", "$10,00"),
        # Zero never has a sign, also when a negative amount rounds to zero
        ("-0.00", "ARS", "$0,00"),
        ("-0.001", "ARS", "$0,00"),
        ("-0.004", "USD", "USD 0,00"),
        # Any other currency: its code in uppercase and a space; codes ignore case
        ("10", "EUR", "EUR 10,00"),
        ("10", "eur", "EUR 10,00"),
        ("1200", "usd", "USD 1.200,00"),
        ("254300.5", "ars", "$254.300,50"),
    ],
)
def test_format_amount(amount: str, currency: str, expected: str) -> None:
    assert format_amount(Decimal(amount), currency) == expected
