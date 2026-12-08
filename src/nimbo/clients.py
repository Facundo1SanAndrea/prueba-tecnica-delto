"""Client data: loads clientes.json into immutable, typed records (read-only)."""

import datetime
import json
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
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


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    document: str  # DNI: loaded, but Account and Movement never carry it
    phone: str
    accounts: tuple[Account, ...]
    movements: tuple[Movement, ...]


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
            )
            for m in raw["movimientos"]
        ),
    )


def _to_decimal(value: int | Decimal) -> Decimal:
    # parse_float only applies to numbers with a decimal point: a balance
    # written as 0 arrives as int. Converting through str keeps it exact.
    return Decimal(str(value))
