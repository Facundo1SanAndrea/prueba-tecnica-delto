"""Tests for the system prompt: the fixed facts it must carry.

They check the facts that come from decisions (phone format, both 0800
schedules, how to block a card, the masks), not the wording. Whether the
model follows the prompt is checked by hand with the real API.
"""

import pytest

from nimbo.prompt import SYSTEM_PROMPT
from nimbo.sensitive import CARD_MASK, CODE_MASK, PASSWORD_MASK


@pytest.mark.parametrize(
    "fact",
    [
        "/login +54911…",  # how to identify, with the "+" (1.25)
        '"+"',
        "0800-555-6462",
        "de 9 a 18 h",  # general attention, atencion.md
        "de 8 a 20 h",  # loss or theft, tarjetas.md
        "Tarjetas > Bloquear",  # block from the app first (1.21)
        "search_faq",
        "número de gestión",  # complaints go to a person, atencion.md
    ],
)
def test_prompt_carries_the_fixed_facts(fact):
    assert fact in SYSTEM_PROMPT


@pytest.mark.parametrize("mask", [CARD_MASK, PASSWORD_MASK, CODE_MASK])
def test_prompt_names_the_exact_masks_of_the_filter(mask):
    # If a mask changes in sensitive.py, the prompt must change with it.
    assert mask in SYSTEM_PROMPT


def test_card_block_comes_before_the_phone_for_loss_or_theft():
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if line.startswith("- Pérdida o robo"))
    assert rule.index("Bloquear") < rule.index("0800-555-6462")


def test_schedule_without_context_gives_both_hours_in_one_rule():
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if "sin otro contexto" in line)
    assert "9 a 18 h" in rule
    assert "8 a 20 h" in rule


def test_mask_rule_says_not_to_repeat_the_warning():
    # The code already showed the fixed warning (1.25); the model must not add another.
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if CARD_MASK in line)
    assert "no repitas el aviso" in rule
    assert "vuelvas a pedir el dato" in rule


def test_prompt_limits_the_scope_to_the_bank():
    assert "Si la consulta no es sobre el banco ni sobre tus cuentas" in SYSTEM_PROMPT
    assert "solo podés ayudar con eso" in SYSTEM_PROMPT


def test_prompt_says_the_assistant_cannot_make_operations():
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if "No podés hacer operaciones" in line)
    for operation in ("bloquear tarjetas", "transferir", "cambiar claves"):
        assert operation in rule
    assert "nunca digas que hiciste una" in rule
    assert "explicá cómo la hace el cliente" in rule


def test_prompt_says_not_to_doubt_previous_answers():
    # The history keeps only text (D2): in later turns the model no longer sees
    # the tool results behind its own answers. Observed with the real API: it
    # "corrected" a right answer. The rule must stay in the Información section.
    rule = (
        "- Tus respuestas anteriores salieron de datos que ya no ves: no las corrijas ni las "
        "pongas en duda salvo que el cliente lo pida; si hace falta, volvé a consultar la "
        "herramienta."
    )
    lines = SYSTEM_PROMPT.splitlines()
    assert rule in lines
    assert lines.index("Información") < lines.index(rule) < lines.index("Seguridad")


def test_off_topic_faq_sections_are_not_mentioned():
    # Pending item (f): the search can return a section that shares words but
    # does not answer. Observed with the real API ("¿cómo pido un préstamo?"):
    # the model said it had no information and then told the cards section.
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if "comparte palabras" in line)
    assert rule.endswith("tomalo como que no hay información y no la menciones.")


def _derivation_rules() -> list[str]:
    lines = SYSTEM_PROMPT.splitlines()
    start = lines.index("Derivación")
    end = lines.index("Casos especiales")
    return lines[start + 1 : end]


def test_without_information_the_assistant_offers_derivation_or_the_0800():
    rule = next(line for line in SYSTEM_PROMPT.splitlines() if "Si no tenés la información" in line)
    assert "ofrecé derivar la consulta a una persona del equipo de atención" in rule
    assert "o llamar al 0800-555-6462 (lunes a viernes de 9 a 18 h)" in rule


def test_escalation_needs_the_consent_of_the_client():
    rule = next(line for line in _derivation_rules() if "escalate_to_human" in line)
    assert "solo si el cliente lo pidió o aceptó tu ofrecimiento" in rule
    for case in ("un reclamo", "un pedido de hablar con una persona", "no pudiste responder"):
        assert case in rule


def test_no_derivation_offered_for_loss_or_theft_but_given_if_asked():
    rule = next(line for line in _derivation_rules() if "pérdida o robo" in line)
    assert rule.startswith("- No ofrezcas derivar por pérdida o robo de tarjeta")
    assert "bloquearla desde la app y llamar al 0800" in rule
    assert rule.endswith("Si el cliente igual pide hablar con una persona, derivá.")


def test_the_model_never_invents_a_ticket_number():
    rule = next(line for line in _derivation_rules() if "número de gestión" in line)
    assert "Nunca inventes un número de gestión" in rule
    assert "el único válido es el que devuelve la herramienta" in rule
    assert "el sistema ya se lo muestra al cliente" in rule


def test_derivation_section_sits_between_security_and_special_cases():
    lines = SYSTEM_PROMPT.splitlines()
    assert lines.index("Seguridad") < lines.index("Derivación") < lines.index("Casos especiales")
    assert len(_derivation_rules()) == 5  # four rules and the blank line before the next title


def test_the_model_never_promises_contact_or_deadlines():
    # Observed with the real API: "Te van a contactar", even to a client who is
    # not identified (the bank has no way to reach them); atencion.md promises
    # no contact either.
    rule = next(line for line in _derivation_rules() if "contactar" in line)
    assert rule == (
        "- No prometas que alguien va a contactar al cliente ni plazos: decile que con el "
        "número de gestión puede seguir su consulta con el equipo de atención."
    )


def _unrecognized_movement_rules() -> list[str]:
    lines = SYSTEM_PROMPT.splitlines()
    return lines[lines.index("Movimientos no reconocidos") + 1 :]


def test_movement_id_is_for_the_tool_only_and_never_shown():
    rule = (
        "- Cada movimiento trae un identificador (mov-…): usalo solo para "
        "report_unrecognized_movement y nunca se lo muestres al cliente."
    )
    lines = SYSTEM_PROMPT.splitlines()
    assert rule in lines
    assert lines.index("Cuentas del cliente") < lines.index(rule)
    assert lines.index(rule) < lines.index("Movimientos no reconocidos")


def test_unrecognized_movement_section_is_last_with_four_rules():
    rules = _unrecognized_movement_rules()
    assert len(rules) == 4
    assert all(rule.startswith("- ") for rule in rules)


def test_report_right_away_asking_only_which_movement():
    # D2: in a later turn the model no longer sees the ids, so it searches again.
    rule = _unrecognized_movement_rules()[0]
    assert rule == (
        "- Si el cliente no reconoce un movimiento, buscalo con get_movements, aunque ya se lo "
        "hayas mostrado, y reportalo enseguida con report_unrecognized_movement. Si no queda "
        "claro cuál es, preguntale cuál antes de reportarlo; no pidas otros datos."
    )


def test_card_advice_only_for_an_expense_and_conditional_on_the_card():
    # The data does not say how a movement was paid: the client decides, not the model.
    rule = _unrecognized_movement_rules()[1]
    assert rule == (
        "- Si es un gasto (no un ingreso), decile que, si se hizo con su tarjeta, la bloquee "
        "desde la app (Tarjetas > Bloquear) y llame al 0800-555-6462, de lunes a viernes de "
        "8 a 20 h. Nunca digas que la bloqueaste."
    )


def test_no_escalation_on_top_of_a_report():
    rule = _unrecognized_movement_rules()[2]
    assert rule == (
        "- Si ya reportaste el movimiento, no lo derives además con escalate_to_human: el "
        "número de gestión ya lo lleva a una persona."
    )


def test_a_movement_that_is_not_there_goes_to_escalation_as_a_complaint():
    rule = _unrecognized_movement_rules()[3]
    assert rule == (
        "- Si el movimiento no aparece entre los del cliente, decíselo y ofrecé derivarlo con "
        "escalate_to_human como reclamo."
    )


def test_prompt_has_no_line_continuation_leftovers():
    # The source uses "\" at the end of lines; none may leak into the text.
    assert "\\" not in SYSTEM_PROMPT
    assert "  " not in SYSTEM_PROMPT


@pytest.mark.parametrize(
    "rule",
    [
        "usá get_monthly_summary y copiá sus cifras",
        "nunca sumes ni restes movimientos vos",
        '"Este mes" es actual',
        '"el mes pasado" es anterior',
        "Decí siempre de qué mes es el resumen",
        '"diferencia del mes", nunca "saldo"',
        "no sumes pesos con dólares ni conviertas monedas",
        "ofrecé los meses disponibles",
    ],
)
def test_monthly_summary_rules_are_in_the_client_accounts_section(rule):
    section = SYSTEM_PROMPT.split("Cuentas del cliente")[1].split("Movimientos no reconocidos")[0]
    assert rule in section
