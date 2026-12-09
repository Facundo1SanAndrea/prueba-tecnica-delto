"""Tools the LLM can call: their definitions and how each one runs.

The client always comes from the session. No tool has a parameter that
identifies a client, and the account tools are only offered (and only run)
when the session has one, so the LLM cannot reach another client's data.
Results are JSON with amounts and dates already formatted as text.
"""

import datetime
import json
import re
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from anthropic.types import ToolParam

from nimbo.clients import (
    DEFAULT_MOVEMENTS_LIMIT,
    MAX_MOVEMENTS_LIMIT,
    Account,
    Client,
    Movement,
    available_months,
    find_movement,
    format_amount,
    get_movements,
    monthly_summary,
)
from nimbo.faq import Retriever
from nimbo.metrics import (
    EVENT_FAQ_SECTION,
    EVENT_TICKET_CATEGORY,
    LABEL_ERROR,
    LABEL_EXISTING_TICKET,
    LABEL_NEW_TICKET,
    LABEL_NO_RESULTS,
    LABEL_OK,
)
from nimbo.session import Session, conversation_text
from nimbo.tickets import (
    CATEGORY_UNRECOGNIZED_MOVEMENT,
    ESCALATION_CATEGORIES,
    PRIORITY_HIGH,
    PRIORITY_NORMAL,
    add_reason,
    create_ticket,
    find_ticket,
)

SEARCH_FAQ = "search_faq"
GET_BALANCE = "get_balance"
GET_MOVEMENTS = "get_movements"
ESCALATE_TO_HUMAN = "escalate_to_human"
REPORT_UNRECOGNIZED_MOVEMENT = "report_unrecognized_movement"
GET_MONTHLY_SUMMARY = "get_monthly_summary"
# Every tool that exists. The metrics keep a tool's name only if it is here:
# the name in a tool call is text the LLM wrote, and it may invent one.
TOOL_NAMES = frozenset(
    {
        SEARCH_FAQ,
        GET_BALANCE,
        GET_MOVEMENTS,
        ESCALATE_TO_HUMAN,
        REPORT_UNRECOGNIZED_MOVEMENT,
        GET_MONTHLY_SUMMARY,
    }
)

# Values of "month" resolved with the system date, so the LLM never does date math.
CURRENT_MONTH = "actual"
PREVIOUS_MONTH = "anterior"
# A fixed table: the names never depend on the locale of the machine.
MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
# [0-9], not \d: \d also matches digits of other scripts, like "２" or "٣".
_YEAR_MONTH = re.compile(r"([0-9]{4})-([0-9]{2})")

SEARCH_FAQ_TOOL: ToolParam = {
    "name": SEARCH_FAQ,
    "description": (
        "Busca en las preguntas frecuentes de Banco Nimbo (atención al cliente, tarjetas, "
        "transferencias y seguridad) y devuelve las secciones más relevantes. Usá las "
        "palabras que usaría el banco (por ejemplo, 'pérdida o robo' en vez de 'me "
        "afanaron'). Si no hay resultados, probá una vez más con otras palabras."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Las palabras clave de la consulta."},
        },
        "required": ["query"],
    },
}

GET_BALANCE_TOOL: ToolParam = {
    "name": GET_BALANCE,
    "description": (
        "Devuelve el saldo de cada cuenta del cliente identificado en esta conversación. "
        "No recibe parámetros: siempre consulta al cliente identificado."
    ),
    "input_schema": {"type": "object", "properties": {}},
}

GET_MOVEMENTS_TOOL: ToolParam = {
    "name": GET_MOVEMENTS,
    "description": (
        "Devuelve los últimos movimientos del cliente identificado en esta conversación, "
        f"del más reciente al más viejo. Por defecto, los últimos {DEFAULT_MOVEMENTS_LIMIT}."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_MOVEMENTS_LIMIT,
                "description": (
                    f"Cuántos movimientos devolver, de 1 a {MAX_MOVEMENTS_LIMIT}. "
                    f"Por defecto, {DEFAULT_MOVEMENTS_LIMIT}."
                ),
            },
            "currency": {
                "type": "string",
                "description": (
                    "Código de moneda para filtrar, por ejemplo ARS o USD. "
                    "Sin este parámetro, todas las monedas."
                ),
            },
        },
    },
}

ESCALATE_TO_HUMAN_TOOL: ToolParam = {
    "name": ESCALATE_TO_HUMAN,
    "description": (
        "Deriva la consulta a una persona del equipo de atención de Banco Nimbo: crea un "
        "ticket y devuelve su número de gestión. Usala solo si el cliente lo pidió o aceptó "
        "que lo derives. Si el cliente pide un reclamo o una persona, llamala enseguida con lo "
        "que ya contó como motivo; no pidas más datos. El ticket queda asociado "
        "automáticamente al cliente identificado en esta conversación, si lo hay; nunca "
        "pidas /login para derivar."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "description": "Qué necesita el cliente, en una o dos oraciones.",
            },
            "category": {
                "type": "string",
                "enum": list(ESCALATION_CATEGORIES),
                "description": (
                    "reclamo: un reclamo del cliente; sin_informacion: una consulta que no "
                    "pudiste responder; pedido_de_persona: el cliente pidió hablar con una persona."
                ),
            },
        },
        "required": ["reason", "category"],
    },
}

REPORT_UNRECOGNIZED_MOVEMENT_TOOL: ToolParam = {
    "name": REPORT_UNRECOGNIZED_MOVEMENT,
    "description": (
        "Reporta un movimiento que el cliente no reconoce: crea un reclamo prioritario para "
        "que el banco lo revise y devuelve su número de gestión. Si el cliente no reconoce un "
        "movimiento, llamala enseguida, sin pedir más datos. Recibe solo el id que devuelve "
        "get_movements: los datos del movimiento y el cliente los toma el sistema."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "movement_id": {
                "type": "string",
                "description": "El id del movimiento tal como lo devuelve get_movements.",
            },
            "reason": {
                "type": "string",
                "description": "Opcional: lo que contó el cliente, en una o dos oraciones.",
            },
        },
        "required": ["movement_id"],
    },
}

GET_MONTHLY_SUMMARY_TOOL: ToolParam = {
    "name": GET_MONTHLY_SUMMARY,
    "description": (
        "Devuelve el resumen de un mes de las cuentas del cliente identificado en esta "
        "conversación, por moneda y ya calculado: ingresos, egresos, diferencia del mes, "
        "cantidad de movimientos y mayor gasto. También devuelve los meses que tienen "
        "movimientos. No recibe datos del cliente: siempre consulta al cliente identificado."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "month": {
                "type": "string",
                # Only a hint for the model: the value is checked in _parse_month.
                "pattern": "^(actual|anterior|[0-9]{4}-(0[1-9]|1[0-2]))$",
                "description": (
                    f"El mes: '{CURRENT_MONTH}' (este mes), '{PREVIOUS_MONTH}' (el mes "
                    "pasado) o AAAA-MM, por ejemplo 2026-11."
                ),
            },
        },
        "required": ["month"],
    },
}

NO_FAQ_RESULTS = (
    "No se encontró información en el FAQ para esa búsqueda. Si todavía no lo hiciste, "
    "probá una vez más con otras palabras, las que usaría el banco. Si tampoco hay "
    "resultados, decile al cliente que no tenés esa información y ofrecele derivar su "
    "consulta a una persona del equipo de atención o llamar al 0800-555-6462 (lunes a "
    "viernes de 9 a 18 h)."
)
# Neutral on purpose: it also covers a currency the client has no movements in
# (the data layer cannot tell "no movements" from "no account in that currency").
NO_MOVEMENTS_NOTE = "No hay movimientos para mostrar."
LIMIT_ERROR = f"limit inválido: tiene que ser un número entero entre 1 y {MAX_MOVEMENTS_LIMIT}."
CURRENCY_ERROR = "currency inválido: tiene que ser un código de moneda, por ejemplo ARS o USD."
QUERY_ERROR = "query inválido: tiene que ser el texto a buscar."
CATEGORY_ERROR = (
    f"category inválido: tiene que ser una de estas: {', '.join(ESCALATION_CATEGORIES)}."
)
REASON_ERROR = "reason inválido: tiene que ser un texto con el motivo de la derivación."
MOVEMENT_ERROR = (
    "movement_id inválido: no es un movimiento del cliente identificado. Volvé a llamar a "
    "get_movements y usá el id tal como aparece; si el movimiento no está, ofrecé derivarlo "
    "con escalate_to_human como reclamo."
)
MONTH_ERROR = (
    f"month inválido: tiene que ser {CURRENT_MONTH}, {PREVIOUS_MONTH} o un mes AAAA-MM, "
    "por ejemplo 2026-11."
)
NO_SUMMARY_NOTE = (
    "No hay movimientos en este mes. Decíselo al cliente y, si hay meses disponibles, "
    "ofrecele alguno."
)
UNRECOGNIZED_MOVEMENT_REASON = "El cliente no reconoce este movimiento."
REPORT_NOTE = (
    "Este número ya lleva el caso a una persona del equipo; no uses escalate_to_human por "
    "este movimiento."
)
UNAVAILABLE_TOOL_ERROR = "La herramienta {name} no está disponible en esta conversación."
# For the metrics: a report is always about this category.
REPORT_TOPIC = (EVENT_TICKET_CATEGORY, CATEGORY_UNRECOGNIZED_MOVEMENT)


@dataclass(frozen=True)
class ToolOutcome:
    """What goes back to the LLM as the tool_result: its text and whether it is an error.

    `label` and `topic` are for the metrics, never shown to the LLM: fixed
    values set by each tool, never text from the input. Without a label, the
    metrics see LABEL_ERROR for an error and LABEL_OK otherwise.
    """

    content: str
    is_error: bool = False
    label: str | None = None
    topic: tuple[str, str] | None = None

    @property
    def metric_label(self) -> str:
        if self.label is not None:
            return self.label
        return LABEL_ERROR if self.is_error else LABEL_OK


def tool_definitions(session: Session) -> list[ToolParam]:
    """Tools offered to the LLM: the account tools only once a client is identified."""
    tools = [SEARCH_FAQ_TOOL, ESCALATE_TO_HUMAN_TOOL]
    if session.client is None:
        return tools
    return [
        *tools,
        GET_BALANCE_TOOL,
        GET_MOVEMENTS_TOOL,
        REPORT_UNRECOGNIZED_MOVEMENT_TOOL,
        GET_MONTHLY_SUMMARY_TOOL,
    ]


def run_tool(
    name: str,
    tool_input: Mapping[str, Any],
    session: Session,
    retriever: Retriever,
    db: sqlite3.Connection,
    today: Callable[[], datetime.date] = datetime.date.today,
) -> ToolOutcome:
    """Run one tool call from the LLM and return its result.

    A tool that this session does not offer (or that does not exist) is an
    error and nothing runs: the offer is checked again here instead of
    trusting the LLM to only call what it was given. Inputs the tool does not
    define (for example a "client_id") are ignored. `today` gives the system
    date; only get_monthly_summary uses it.
    """
    if name not in {tool["name"] for tool in tool_definitions(session)}:
        return ToolOutcome(UNAVAILABLE_TOOL_ERROR.format(name=name), is_error=True)
    if name == SEARCH_FAQ:
        return _search_faq(tool_input, retriever)
    if name == ESCALATE_TO_HUMAN:
        return _escalate(tool_input, session, db)
    # Account tools are only offered with a client, so session.client is set here.
    if name == GET_BALANCE:
        return _get_balance(session.client)
    if name == REPORT_UNRECOGNIZED_MOVEMENT:
        return _report_unrecognized(tool_input, session, db)
    if name == GET_MONTHLY_SUMMARY:
        return _get_monthly_summary(session.client, tool_input, today())
    return _get_movements(session.client, tool_input)


def open_ticket(
    session: Session,
    db: sqlite3.Connection,
    *,
    category: str,
    priority: str,
    reason: str,
    details: str | None = None,
) -> str:
    """Open a ticket for the client of the session and note it for this turn's confirmations.

    Every tool that opens a ticket goes through here: the client always comes
    from the session (None if nobody is identified), never from the LLM, and
    the core shows one confirmation per number in session.new_tickets. The
    conversation also comes from the session: what was said since the last
    /login, plus this turn's masked message.
    """
    client_id = session.client.id if session.client is not None else None
    number = create_ticket(
        db,
        client_id=client_id,
        category=category,
        priority=priority,
        reason=reason,
        details=details,
        conversation=conversation_text(session.history, session.current_message),
    )
    session.new_tickets.append(number)
    return number


def format_date(date: datetime.date) -> str:
    """Format a date Argentine style: 2026-11-28 -> 28/11/2026."""
    return date.strftime("%d/%m/%Y")


def _search_faq(tool_input: Mapping[str, Any], retriever: Retriever) -> ToolOutcome:
    query = tool_input.get("query")
    if not isinstance(query, str):
        return ToolOutcome(QUERY_ERROR, is_error=True)
    sections = retriever.search(query)
    if not sections:
        return ToolOutcome(NO_FAQ_RESULTS, label=LABEL_NO_RESULTS)
    # The score is for tests and debugging; the LLM gets only what it can use.
    # The metrics keep only the best section's file and title (the bank's text),
    # never the query, which the LLM wrote from the client's message.
    best = sections[0]
    return _json(
        {
            "sections": [
                {"source": section.source, "title": section.title, "text": section.text}
                for section in sections
            ]
        },
        label=LABEL_OK,
        topic=(EVENT_FAQ_SECTION, f"{best.source} > {best.title}"),
    )


def _escalate(
    tool_input: Mapping[str, Any], session: Session, db: sqlite3.Connection
) -> ToolOutcome:
    category = tool_input.get("category")
    if not isinstance(category, str) or category not in ESCALATION_CATEGORIES:
        return ToolOutcome(CATEGORY_ERROR, is_error=True)
    reason = tool_input.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return ToolOutcome(REASON_ERROR, is_error=True)
    # One ticket per conversation: a second call gets the same number, and no
    # new confirmation (nothing is added to session.new_tickets). Its reason is
    # added to the ticket, so what the client asked this time is not lost.
    if session.ticket_number is not None:
        add_reason(
            db,
            session.ticket_number,
            reason.strip(),
            conversation_text(session.history, session.current_message),
        )
        return _json(
            {"ticket_number": session.ticket_number, "already_created": True, "reason_added": True},
            label=LABEL_EXISTING_TICKET,
            topic=(EVENT_TICKET_CATEGORY, category),
        )
    # The priority is fixed here; a "priority" (or "client_id") in the input is ignored.
    session.ticket_number = open_ticket(
        session, db, category=category, priority=PRIORITY_NORMAL, reason=reason.strip()
    )
    # The category is safe to keep: it was checked against ESCALATION_CATEGORIES.
    return _json(
        {"ticket_number": session.ticket_number, "already_created": False},
        label=LABEL_NEW_TICKET,
        topic=(EVENT_TICKET_CATEGORY, category),
    )


def _report_unrecognized(
    tool_input: Mapping[str, Any], session: Session, db: sqlite3.Connection
) -> ToolOutcome:
    # Only offered with a client, so session.client is set here. The movement is
    # searched among this client's movements only: an id of another client, or
    # an invented one, is not found and no ticket is stored.
    client = session.client
    wanted_id = tool_input.get("movement_id")
    movement = find_movement(client, wanted_id) if isinstance(wanted_id, str) else None
    if movement is None:
        return ToolOutcome(MOVEMENT_ERROR, is_error=True)
    shown = _movement_json(movement)
    del shown["id"]  # the LLM already has it; this is what it confirms to the client

    # One ticket per movement, also across runs: an existing one is returned
    # without open_ticket, so no new confirmation is shown.
    existing = find_ticket(
        db, client_id=client.id, category=CATEGORY_UNRECOGNIZED_MOVEMENT, movement_id=movement.id
    )
    if existing is not None:
        return _json(
            {
                "ticket_number": existing,
                "already_created": True,
                "movement": shown,
                "note": REPORT_NOTE,
            },
            label=LABEL_EXISTING_TICKET,
            topic=REPORT_TOPIC,
        )

    reason = tool_input.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        reason = UNRECOGNIZED_MOVEMENT_REASON
    # Category, priority and details are fixed here, from the bank's data; any
    # amount, description, client_id or priority in the input is ignored.
    number = open_ticket(
        session,
        db,
        category=CATEGORY_UNRECOGNIZED_MOVEMENT,
        priority=PRIORITY_HIGH,
        reason=reason.strip(),
        details=_movement_details(movement),
    )
    return _json(
        {"ticket_number": number, "already_created": False, "movement": shown, "note": REPORT_NOTE},
        label=LABEL_NEW_TICKET,
        topic=REPORT_TOPIC,
    )


def _movement_details(movement: Movement) -> str:
    """The movement for the ticket: raw data (ISO date, exact amount), not formatted."""
    return json.dumps(
        {
            "movement_id": movement.id,
            "date": movement.date.isoformat(),
            "description": movement.description,
            "amount": str(movement.amount),
            "currency": movement.currency,
        },
        ensure_ascii=False,
    )


def _get_balance(client: Client) -> ToolOutcome:
    # Built from each Account, never from the Client: no DNI, no phone.
    return _json({"accounts": [_account_json(account) for account in client.accounts]})


def _get_movements(client: Client, tool_input: Mapping[str, Any]) -> ToolOutcome:
    limit = _parse_limit(tool_input.get("limit", DEFAULT_MOVEMENTS_LIMIT))
    if limit is None:
        return ToolOutcome(LIMIT_ERROR, is_error=True)
    currency = tool_input.get("currency")
    if currency is not None and not isinstance(currency, str):
        return ToolOutcome(CURRENCY_ERROR, is_error=True)
    try:
        # The range (1 to MAX_MOVEMENTS_LIMIT) is checked by get_movements.
        movements = get_movements(client, limit=limit, currency=currency)
    except ValueError:
        return ToolOutcome(LIMIT_ERROR, is_error=True)
    if not movements:
        return _json({"movements": [], "note": NO_MOVEMENTS_NOTE})
    return _json({"movements": [_movement_json(movement) for movement in movements]})


def _parse_limit(value: object) -> int | None:
    """Return the limit as an int, or None if it is not a whole number.

    Accepts an int or a text of ASCII digits only ("5" -> 5). bool is
    rejected first because in Python True is an int worth 1. The range is
    not checked here.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    # isascii() leaves out digits like "²" or "٣", which isdigit() alone accepts.
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value)
    return None


def _get_monthly_summary(
    client: Client, tool_input: Mapping[str, Any], today: datetime.date
) -> ToolOutcome:
    parsed = _parse_month(tool_input.get("month"), today)
    if parsed is None:
        return ToolOutcome(MONTH_ERROR, is_error=True)
    year, month = parsed
    # The sums come from monthly_summary (exact Decimal); here they only become
    # text, so the LLM never gets a number it could add up.
    currencies = [
        {
            "currency": summary.currency,
            "income": format_amount(summary.income, summary.currency),
            "expenses": format_amount(summary.expenses, summary.currency),
            "net": format_amount(summary.net, summary.currency),
            "movements": summary.movements,
            "largest_expense": (
                None
                if summary.largest_expense is None
                else {
                    "date": format_date(summary.largest_expense.date),
                    "description": summary.largest_expense.description,
                    # As a positive number, like the expenses.
                    "amount": format_amount(-summary.largest_expense.amount, summary.currency),
                }
            ),
        }
        for summary in monthly_summary(client, year, month)
    ]
    data: dict[str, Any] = {
        "month": _month_json(year, month),
        "currencies": currencies,
        "available_months": [_month_json(y, m) for y, m in available_months(client)],
    }
    if not currencies:
        data["note"] = NO_SUMMARY_NOTE
        return _json(data, label=LABEL_NO_RESULTS)
    return _json(data)


def _parse_month(value: object, today: datetime.date) -> tuple[int, int] | None:
    """Return the month asked for as (year, month), or None if it is not valid.

    "actual" and "anterior" (in any case) are resolved with today; otherwise
    the value must be exactly AAAA-MM with ASCII digits and a month from 01 to
    12. A future or very old month is valid: it just has no movements.
    """
    if not isinstance(value, str):
        return None
    relative = value.lower()
    if relative == CURRENT_MONTH:
        return today.year, today.month
    if relative == PREVIOUS_MONTH:
        if today.month == 1:
            return today.year - 1, 12
        return today.year, today.month - 1
    # fullmatch: nothing before or after, not even a trailing newline.
    match = _YEAR_MONTH.fullmatch(value)
    if match is None:
        return None
    year, month = int(match[1]), int(match[2])
    if not 1 <= month <= 12:
        return None
    return year, month


def _month_json(year: int, month: int) -> dict[str, str]:
    """A month for the LLM: {"code": "2026-11", "name": "noviembre de 2026"}."""
    return {"code": f"{year:04d}-{month:02d}", "name": f"{MONTH_NAMES[month - 1]} de {year}"}


def _account_json(account: Account) -> dict[str, str]:
    return {
        "type": account.label,
        "currency": account.currency,
        "balance": format_amount(account.balance, account.currency),
    }


def _movement_json(movement: Movement) -> dict[str, str]:
    return {
        "id": movement.id,
        "date": format_date(movement.date),
        "description": movement.description,
        "amount": format_amount(movement.amount, movement.currency),
    }


def _json(
    data: dict[str, Any], *, label: str = LABEL_OK, topic: tuple[str, str] | None = None
) -> ToolOutcome:
    # ensure_ascii=False keeps accents readable: "Débito", not "Débito".
    return ToolOutcome(json.dumps(data, ensure_ascii=False), label=label, topic=topic)
