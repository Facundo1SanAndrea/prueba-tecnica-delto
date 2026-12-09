import dataclasses

import pytest

from nimbo.clients import load_clients
from nimbo.config import DATA_DIR_ENV_VAR
from nimbo.sensitive import FilterResult, SensitiveKind, _passes_luhn, mask_sensitive

# --- Luhn ---


@pytest.mark.parametrize(
    "digits",
    [
        "4111111111111111",  # Visa test card
        "5500000000000004",  # Mastercard test card: the doubled 5 (10) must become 1
        "378282246310005",  # Amex test card, 15 digits (odd length)
    ],
)
def test_luhn_accepts_valid_card_numbers(digits: str) -> None:
    assert _passes_luhn(digits)


@pytest.mark.parametrize(
    "digits",
    [
        "4111111111111112",  # last digit (the check digit) changed
        "4111111121111111",  # one digit in the middle changed
        "5500000000000005",
    ],
)
def test_luhn_rejects_a_changed_digit(digits: str) -> None:
    assert not _passes_luhn(digits)


# --- Result ---


def test_text_without_sensitive_data_is_returned_unchanged() -> None:
    result = mask_sensitive("¿cuál es mi saldo?")

    assert result == FilterResult(text="¿cuál es mi saldo?", found=frozenset())


def test_filter_result_is_immutable() -> None:
    result = mask_sensitive("hola")

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.text = "otro"  # type: ignore[misc]


# --- Card number ---


CARD_CASES = [
    ("mi tarjeta es 4111 1111 1111 1111", "mi tarjeta es [TARJETA OCULTA]"),
    ("4111-1111-1111-1111", "[TARJETA OCULTA]"),
    ("4111111111111111", "[TARJETA OCULTA]"),
    ("3782 822463 10005", "[TARJETA OCULTA]"),  # 4-6-5 (American Express)
    ("4111111111002", "[TARJETA OCULTA]"),  # 13 digits together, the minimum
    ("4111111111000000002", "[TARJETA OCULTA]"),  # 19 digits together, the maximum
    ("4111 1111 1100 0000 002", "[TARJETA OCULTA]"),  # 4-4-4-4 plus a final group of 3
    (
        "tarjeta 4111 1111 1111 1111, vence en marzo",
        "tarjeta [TARJETA OCULTA], vence en marzo",
    ),
    # A short number right after the card (a CVV with no context word): 19 digits fail
    # Luhn, but the 16 of the card pass, so the card is masked and the rest is kept.
    ("4111 1111 1111 1111 123", "[TARJETA OCULTA] 123"),
    ("4111111111111111 y 5500000000000004", "[TARJETA OCULTA] y [TARJETA OCULTA]"),
    # Documented residual risk: a phone written without "+" that passes Luhn
    # cannot be told apart from a card.
    ("5491155550003", "[TARJETA OCULTA]"),
]


@pytest.mark.parametrize(("text", "expected"), CARD_CASES)
def test_card_numbers_are_masked(text: str, expected: str) -> None:
    assert mask_sensitive(text) == FilterResult(
        text=expected, found=frozenset({SensitiveKind.CARD})
    )


NOT_CARD_TEXTS = [
    "4111 1111 1111 1112",  # does not pass Luhn
    "mi teléfono es +5491155550003",  # 13 digits that pass Luhn, but with "+": a phone
    "mi CBU es 2850590940090418135201",  # 22 digits; 5 of its 13-19 digit runs pass Luhn
    # The search takes the longest run first and goes on after it, so only the first
    # 19 digits and the last 19 are ever checked. These 22 digits were built so both
    # pass Luhn: without the digit borders, part of them would be masked as a card.
    "mi CBU es 2850590940090418137000",
    "411111111109",  # 12 digits that pass Luhn: too short
    "41111111110000000009",  # 20 digits that pass Luhn: too long
    "mi DNI es 30123456",
    "0800-555-6462",  # passes Luhn, but has 11 digits
    "$254.300,50",
    "1200",
    "08/12/2026",
    "la tarjeta terminada en 4417",
]


@pytest.mark.parametrize("text", NOT_CARD_TEXTS)
def test_numbers_that_are_not_cards_are_kept(text: str) -> None:
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


KNOWN_LIMIT_SEPARATOR_TEXTS = ["4111.1111.1111.1111", "4111/1111/1111/1111"]


@pytest.mark.parametrize("text", KNOWN_LIMIT_SEPARATOR_TEXTS)
def test_known_limit_dots_and_slashes_are_not_card_separators(text: str) -> None:
    """Known limit, not a guarantee: a card written with dots or slashes is NOT masked.

    Only a space or a hyphen separate card groups (design decision), so amounts and
    dates never form a card. The cost is this leak; the test pins it down so that
    widening the separators is a deliberate change, not an accident.
    """
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


def test_client_phones_are_not_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    phones = [client.phone for client in load_clients()]

    assert phones  # the test must not pass with an empty list
    for phone in phones:
        text = f"mi teléfono es {phone}"
        assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


# --- Password ---


PASSWORD_CASES = [
    ("mi clave es Nimbo2024", "mi clave es [CLAVE OCULTA]"),
    (
        "mi clave es Nimbo2024. ¿Por qué no puedo entrar?",
        "mi clave es [CLAVE OCULTA]. ¿Por qué no puedo entrar?",
    ),
    ("mi clave es Nimbo2024!!", "mi clave es [CLAVE OCULTA]!!"),
    ("MI CLAVE ES Nimbo2024", "MI CLAVE ES [CLAVE OCULTA]"),
    ("Contraseña: abc123", "Contraseña: [CLAVE OCULTA]"),
    ("contrasena = abc123", "contrasena = [CLAVE OCULTA]"),
    ("PASSWORD = abc123", "PASSWORD = [CLAVE OCULTA]"),
    ("clave:abc123", "clave:[CLAVE OCULTA]"),
    ("mi clave es: abc123", "mi clave es: [CLAVE OCULTA]"),
    # A dot inside the password is part of it; only the final punctuation stays out.
    ("mi clave es abc.def.", "mi clave es [CLAVE OCULTA]."),
    # Up to 3 words between the keyword and the connector.
    ("mi clave de home banking es Nimbo2024", "mi clave de home banking es [CLAVE OCULTA]"),
    # With two connectors, the first one wins: taking the farthest one would mask
    # "nueva" and let the password through.
    ("mi clave es Nimbo2024 y es nueva", "mi clave es [CLAVE OCULTA] y es nueva"),
    # Documented false positives: masking too much is cheap, letting a password through is not.
    ("mi clave es incorrecta", "mi clave es [CLAVE OCULTA]"),
    ("la clave de home banking es incorrecta", "la clave de home banking es [CLAVE OCULTA]"),
]


@pytest.mark.parametrize(("text", "expected"), PASSWORD_CASES)
def test_passwords_are_masked(text: str, expected: str) -> None:
    assert mask_sensitive(text) == FilterResult(
        text=expected, found=frozenset({SensitiveKind.PASSWORD})
    )


NOT_PASSWORD_TEXTS = [
    "olvidé mi clave nueva",  # no connector
    "¿cuál es mi clave?",
    "mi clave de la app nueva es Nimbo2024",  # known limit: 4 words in between
    "mi clave anda mal. Es raro",  # the words in between do not cross a "."
    "¿sirve la clave vieja? Es urgente",  # ... nor a "?"
    "las claves son distintas",  # "claves" is not the keyword "clave"
    "el cónclave es mañana",  # "clave" inside another word is not the keyword
    "mi clave es ...",  # punctuation alone is not a password
    "mi clave es [CLAVE OCULTA]",  # already masked
]


@pytest.mark.parametrize("text", NOT_PASSWORD_TEXTS)
def test_text_without_a_password_is_kept(text: str) -> None:
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


def test_masking_a_password_twice_changes_nothing() -> None:
    # The mask itself contains the word "CLAVE": on a second pass it must not act as a
    # keyword and take "fácil" (3 words later, after "es") as a password.
    once = mask_sensitive("mi clave es Nimbo2024 y no es fácil")

    assert once.text == "mi clave es [CLAVE OCULTA] y no es fácil"
    assert mask_sensitive(once.text).text == once.text


# --- Codes ---


CODE_CASES = [
    ("mi cvv es 123", "mi cvv es [CÓDIGO OCULTO]"),
    ("el código del sms es 482913", "el código del sms es [CÓDIGO OCULTO]"),
    ("me llegó el CODIGO 4829", "me llegó el CODIGO [CÓDIGO OCULTO]"),
    ("el token es 12345678", "el token es [CÓDIGO OCULTO]"),  # 8 digits, the maximum
    ("cvc: 123", "cvc: [CÓDIGO OCULTO]"),
    ("pin=1234", "pin=[CÓDIGO OCULTO]"),
    ("mi cvv es 123.", "mi cvv es [CÓDIGO OCULTO]."),  # the final dot is not part of it
    # 5th word after the context word: the edge of the window.
    ("el CVV de mi tarjeta es 123", "el CVV de mi tarjeta es [CÓDIGO OCULTO]"),
    # Documented false positive: masking too much is cheap, letting a code through is not.
    ("el pin lo cambié hace 120 días", "el pin lo cambié hace [CÓDIGO OCULTO] días"),
    # Every number in the window is masked.
    ("el código es 123 o 456", "el código es [CÓDIGO OCULTO] o [CÓDIGO OCULTO]"),
    # Context words with an optional plural (códigos, tokens, pins, claves).
    ("los códigos son 1234 y 5678", "los códigos son [CÓDIGO OCULTO] y [CÓDIGO OCULTO]"),
    # "pin" is inside the window of "cvv" and still opens its own window.
    ("el cvv es 123 y el pin es 4567", "el cvv es [CÓDIGO OCULTO] y el pin es [CÓDIGO OCULTO]"),
    # The dot of "10.30" (between digits) does not end the window: 4829 is the 5th word.
    ("el sms de las 10.30 decía 4829", "el sms de las 10.30 decía [CÓDIGO OCULTO]"),
    # No connector after "clave", so it is not a password: the code rule takes it.
    ("la clave del token 482913", "la clave del token [CÓDIGO OCULTO]"),
]


@pytest.mark.parametrize(("text", "expected"), CODE_CASES)
def test_codes_are_masked(text: str, expected: str) -> None:
    assert mask_sensitive(text) == FilterResult(
        text=expected, found=frozenset({SensitiveKind.CODE})
    )


NOT_CODE_TEXTS = [
    "el pin lo cambié hace más de 120 días",  # 6th word: outside the window
    "¿cuál es mi clave? tengo 1500 pesos",  # the window does not cross a "?"
    "olvidé el token. Pagué 1500 pesos",  # ... nor a "."
    # The same, with the punctuation further inside the window, not glued to the
    # context word (there the separator alone already stops it).
    "el token llegó tarde. Pagué 1500 pesos",
    "el pin no anda? Pagué 1500 pesos",
    "el token me cobró $1.500",  # part of an amount (left side)
    "el token cuesta 250,50",  # part of an amount (right side)
    "mi cvv es 12",  # 2 digits: too short
    "mi cvv es 123456789",  # 9 digits: too long
    "el token es abc123",  # glued to letters
    "el token es 123abc",
    "el cónclave de 2025 fue largo",  # "clave" inside another word
    "mostrame los últimos 10 movimientos",
    "mi DNI es 30123456",
    "transferí 1200 pesos",
    "el número de gestión es 12345",  # "número" is not a context word
]


@pytest.mark.parametrize("text", NOT_CODE_TEXTS)
def test_numbers_that_are_not_codes_are_kept(text: str) -> None:
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


def test_a_context_word_inside_a_mask_does_not_count() -> None:
    # "1500" is the 5th word after the "CLAVE" of the mask, but the 6th after the real "clave".
    result = mask_sensitive("mi clave es Nimbo2024 y después pagué 1500 pesos")

    assert result == FilterResult(
        text="mi clave es [CLAVE OCULTA] y después pagué 1500 pesos",
        found=frozenset({SensitiveKind.PASSWORD}),
    )


def test_masking_card_password_and_code_twice_changes_nothing() -> None:
    once = mask_sensitive(
        "mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 "
        "y el cvv es 123 y después pagué 1500 pesos"
    )

    assert once == FilterResult(
        text=(
            "mi tarjeta es [TARJETA OCULTA], mi clave es [CLAVE OCULTA] "
            "y el cvv es [CÓDIGO OCULTO] y después pagué 1500 pesos"
        ),
        found=frozenset({SensitiveKind.CARD, SensitiveKind.PASSWORD, SensitiveKind.CODE}),
    )
    # On the second pass "CÓDIGO" of the mask is 5 words away from 1500: it must not count.
    assert mask_sensitive(once.text).text == once.text


# --- Order of the rules and several data in one message ---

CARD = SensitiveKind.CARD
CODE = SensitiveKind.CODE
PASSWORD = SensitiveKind.PASSWORD

ORDER_CASES = [
    # The password rule runs before the code rule: a numeric password is a password.
    ("mi clave es 1234", "mi clave es [CLAVE OCULTA]", {PASSWORD}),
    ("mi clave del token es 482913", "mi clave del token es [CLAVE OCULTA]", {PASSWORD}),
    # The card rule runs first. If the password rule ran before, it would take only "4111"
    # and leave 12 digits that are no longer a card.
    ("mi clave es 4111 1111 1111 1111", "mi clave es [TARJETA OCULTA]", {CARD}),
    # A card inside the window of a context word ("4111" is the 5th word after "sms"):
    # if the code rule ran before, it would mask "4111" and leave 12 digits visible.
    (
        "el sms decía que mi tarjeta 4111 1111 1111 1111 está bloqueada",
        "el sms decía que mi tarjeta [TARJETA OCULTA] está bloqueada",
        {CARD},
    ),
    (
        "mi tarjeta es 4111 1111 1111 1111 y el cvv 123",
        "mi tarjeta es [TARJETA OCULTA] y el cvv [CÓDIGO OCULTO]",
        {CARD, CODE},
    ),
    # Card, password and code in one message; the amount is inside the window of "cvv"
    # and must stay as it is.
    (
        "mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 y el cvv es 123 "
        "y pagué $254.300,50",
        "mi tarjeta es [TARJETA OCULTA], mi clave es [CLAVE OCULTA] y el cvv es "
        "[CÓDIGO OCULTO] y pagué $254.300,50",
        {CARD, PASSWORD, CODE},
    ),
]


@pytest.mark.parametrize(("text", "expected", "kinds"), ORDER_CASES)
def test_rules_apply_in_order_and_report_every_kind(
    text: str, expected: str, kinds: set[SensitiveKind]
) -> None:
    assert mask_sensitive(text) == FilterResult(text=expected, found=frozenset(kinds))


# --- Idempotence over every case of this file ---

ALL_TEXTS = [
    *(text for text, _ in CARD_CASES),
    *NOT_CARD_TEXTS,
    *KNOWN_LIMIT_SEPARATOR_TEXTS,
    *(text for text, _ in PASSWORD_CASES),
    *NOT_PASSWORD_TEXTS,
    *(text for text, _ in CODE_CASES),
    *NOT_CODE_TEXTS,
    *(text for text, _, _ in ORDER_CASES),
    "mi clave es Nimbo2024 y después pagué 1500 pesos",
    # The spec scenario "Filtrar dos veces da lo mismo": on the second pass the "CÓDIGO"
    # of the mask is 5 words away from 1500.
    "mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 "
    "y el cvv es 123 y después pagué 1500 pesos",
]


@pytest.mark.parametrize("text", ALL_TEXTS)
def test_masking_twice_is_the_same_as_masking_once(text: str) -> None:
    once = mask_sensitive(text)

    # The second pass finds nothing: no mask is taken as data, and nothing that was
    # kept on the first pass is masked on the second.
    assert mask_sensitive(once.text) == FilterResult(text=once.text, found=frozenset())
