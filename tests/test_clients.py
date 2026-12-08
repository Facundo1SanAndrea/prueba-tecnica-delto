import dataclasses
import datetime
import json
from decimal import Decimal
from pathlib import Path

import pytest

from nimbo.clients import (
    ACCOUNT_TYPE_LABELS,
    Account,
    Client,
    find_client_by_phone,
    load_clients,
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
