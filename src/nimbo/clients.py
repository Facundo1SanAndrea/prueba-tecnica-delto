"""Client data: loads clientes.json into immutable, typed records (read-only)."""

import datetime
import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from nimbo.config import data_dir

CLIENTS_FILENAME = "clientes.json"

ACCOUNT_TYPE_LABELS = {
    "caja_ahorro": "Caja de ahorro",
    "cuenta_corriente": "Cuenta corriente",
}

# Characters ignored when comparing phones: spaces, dashes and parentheses.
_PHONE_SEPARATORS = str.maketrans("", "", " -()")

DEFAULT_MOVEMENTS_LIMIT = 5
MAX_MOVEMENTS_LIMIT = 20

MOVEMENT_ID_PREFIX = "mov-"
MOVEMENT_ID_LENGTH = 6  # hex characters after the prefix

_CENTS = Decimal("0.01")
# Python formats 1234.5 as "1,234.50"; swapping both separators gives "1.234,50".
_TO_ARGENTINE_SEPARATORS = str.maketrans(",.", ".,")


@dataclass(frozen=True)
class Account:
    type: str
    currency: str
    balance: Decimal

    @property
    def label(self) -> str:
        """Readable account type. Unknown types are humanized: plazo_fijo -> Plazo fijo."""
        return ACCOUNT_TYPE_LABELS.get(self.type, self.type.replace("_", " ").capitalize())


@dataclass(frozen=True)
class Movement:
    date: datetime.date
    currency: str
    description: str
    amount: Decimal
    id: str  # movement_id() of the client and its position in the file


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    document: str  # DNI: loaded, but Account and Movement never carry it
    phone: str
    accounts: tuple[Account, ...]
    movements: tuple[Movement, ...]


@dataclass(frozen=True)
class CurrencySummary:
    """Totals of one month in one currency. Exact sums: nothing is rounded here."""

    currency: str  # code in uppercase
    income: Decimal  # sum of the positive amounts
    expenses: Decimal  # sum of the negative amounts, as a positive number
    net: Decimal  # income - expenses, with sign
    movements: int
    largest_expense: Movement | None  # None if there were no expenses


def load_clients(path: Path | None = None) -> list[Client]:
    """Load every client from clientes.json, by default from the configured data folder."""
    if path is None:
        path = data_dir() / CLIENTS_FILENAME
    with path.open(encoding="utf-8") as file:
        # parse_float=Decimal builds amounts straight from the JSON text,
        # so they never go through float (254300.50 stays exact).
        raw_clients = json.load(file, parse_float=Decimal)
    return [_parse_client(raw) for raw in raw_clients]


def find_client_by_phone(clients: Iterable[Client], phone: str) -> Client | None:
    """Return the client with that phone, or None if there is none.

    Spaces, dashes and parentheses are ignored on both sides; everything else
    must match exactly (a number without the leading + does not match).
    """
    wanted = _normalize_phone(phone)
    return next((c for c in clients if _normalize_phone(c.phone) == wanted), None)


def get_movements(
    client: Client, limit: int = DEFAULT_MOVEMENTS_LIMIT, currency: str | None = None
) -> list[Movement]:
    """Return the client's most recent movements first, optionally in one currency only.

    Raises ValueError if limit is not between 1 and MAX_MOVEMENTS_LIMIT. The
    limit is checked first, so an invalid request fails even for a client with
    no movements. A currency the client has no movements in gives an empty list.
    """
    if not 1 <= limit <= MAX_MOVEMENTS_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_MOVEMENTS_LIMIT}, got {limit}")

    movements = client.movements
    if currency is not None:
        movements = tuple(m for m in movements if m.currency.upper() == currency.upper())

    # Sorted on every call instead of trusting the file order. Python's sort is
    # stable (also with reverse=True): movements on the same date keep their order.
    return sorted(movements, key=lambda m: m.date, reverse=True)[:limit]


def movement_id(client_id: str, position: int) -> str:
    """Identifier of a movement: "mov-" and 6 hex characters, e.g. mov-c61357.

    A SHA-256 of the client id and the position of the movement in the file
    (from 0). The same on every call and every run, different between
    clients, and it carries no data of the movement. Never hash(): Python
    salts the hash of a str differently on each run (PYTHONHASHSEED), and the
    tickets compare identifiers stored by earlier runs.
    """
    digest = hashlib.sha256(f"{client_id}:{position}".encode()).hexdigest()
    return MOVEMENT_ID_PREFIX + digest[:MOVEMENT_ID_LENGTH]


def find_movement(client: Client, wanted_id: str) -> Movement | None:
    """Return the movement of this client with that identifier, or None.

    Only the client's own movements are searched: an identifier of another
    client, or an invented one, is not found.
    """
    return next((m for m in client.movements if m.id == wanted_id), None)


def monthly_summary(client: Client, year: int, month: int) -> list[CurrencySummary]:
    """Summarize the client's movements of one month, one entry per currency.

    Currencies are compared in uppercase (like get_movements) and never mixed;
    they come in alphabetical order of their code. A month without movements
    gives an empty list. Amounts are summed exactly: rounding happens only
    once, when format_amount shows them.
    """
    by_currency: dict[str, list[Movement]] = {}
    for movement in client.movements:
        if (movement.date.year, movement.date.month) == (year, month):
            by_currency.setdefault(movement.currency.upper(), []).append(movement)
    return [_summarize(code, movements) for code, movements in sorted(by_currency.items())]


def available_months(client: Client) -> list[tuple[int, int]]:
    """Months with at least one movement, as (year, month), most recent first."""
    return sorted({(m.date.year, m.date.month) for m in client.movements}, reverse=True)


def _summarize(currency: str, movements: list[Movement]) -> CurrencySummary:
    """Totals of the movements of one currency (already filtered by month)."""
    spent = [m for m in movements if m.amount < 0]
    income = sum((m.amount for m in movements if m.amount > 0), Decimal(0))
    expenses = -sum((m.amount for m in spent), Decimal(0))
    # The most negative amount; on a tie, the most recent date. min() keeps the
    # first of the remaining ties, so with the same date the file order decides.
    largest = min(spent, key=lambda m: (m.amount, -m.date.toordinal()), default=None)
    return CurrencySummary(
        currency=currency,
        income=income,
        expenses=expenses,
        net=income - expenses,
        movements=len(movements),
        largest_expense=largest,
    )


def format_amount(amount: Decimal, currency: str) -> str:
    """Format an amount Argentine style: $254.300,50, USD 1.200,00, -$18.500,00.

    Always 2 decimals, rounded half up (10.005 -> 10,01). ARS uses "$"; any
    other currency uses its code in uppercase and a space. The sign is decided
    after rounding, so an amount that rounds to zero never shows a minus sign.
    """
    rounded = amount.quantize(_CENTS, rounding=ROUND_HALF_UP)
    code = currency.upper()
    prefix = "$" if code == "ARS" else f"{code} "
    number = f"{abs(rounded):,.2f}".translate(_TO_ARGENTINE_SEPARATORS)
    sign = "-" if rounded < 0 else ""
    return f"{sign}{prefix}{number}"


def _normalize_phone(phone: str) -> str:
    """Remove spaces, dashes and parentheses: +54 9 (11) 5555-0001 -> +5491155550001."""
    return phone.translate(_PHONE_SEPARATORS)


def _parse_client(raw: dict[str, Any]) -> Client:
    """Map one client from the JSON (Spanish keys) to a Client (English names)."""
    return Client(
        id=raw["id"],
        name=raw["nombre"],
        document=raw["documento"],
        phone=raw["telefono"],
        accounts=tuple(
            Account(type=a["tipo"], currency=a["moneda"], balance=_to_decimal(a["saldo"]))
            for a in raw["cuentas"]
        ),
        movements=tuple(
            Movement(
                date=datetime.date.fromisoformat(m["fecha"]),
                currency=m["moneda"],
                description=m["descripcion"],
                amount=_to_decimal(m["monto"]),
                id=movement_id(raw["id"], position),
            )
            for position, m in enumerate(raw["movimientos"])
        ),
    )


def _to_decimal(value: int | Decimal) -> Decimal:
    # parse_float only applies to numbers with a decimal point: a balance
    # written as 0 arrives as int. Converting through str keeps it exact.
    return Decimal(str(value))
