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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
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
    ],
)
def test_card_numbers_are_masked(text: str, expected: str) -> None:
    assert mask_sensitive(text) == FilterResult(
        text=expected, found=frozenset({SensitiveKind.CARD})
    )


@pytest.mark.parametrize(
    "text",
    [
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
    ],
)
def test_numbers_that_are_not_cards_are_kept(text: str) -> None:
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


@pytest.mark.parametrize("text", ["4111.1111.1111.1111", "4111/1111/1111/1111"])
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
        assert mask_sensitive(f"mi teléfono es {phone}").text == f"mi teléfono es {phone}"


# --- Password ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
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
    ],
)
def test_passwords_are_masked(text: str, expected: str) -> None:
    assert mask_sensitive(text) == FilterResult(
        text=expected, found=frozenset({SensitiveKind.PASSWORD})
    )


@pytest.mark.parametrize(
    "text",
    [
        "olvidé mi clave nueva",  # no connector
        "¿cuál es mi clave?",
        "mi clave de la app nueva es Nimbo2024",  # known limit: 4 words in between
        "mi clave anda mal. Es raro",  # the words in between do not cross a "."
        "¿sirve la clave vieja? Es urgente",  # ... nor a "?"
        "las claves son distintas",  # "claves" is not the keyword "clave"
        "el cónclave es mañana",  # "clave" inside another word is not the keyword
        "mi clave es ...",  # punctuation alone is not a password
        "mi clave es [CLAVE OCULTA]",  # already masked
    ],
)
def test_text_without_a_password_is_kept(text: str) -> None:
    assert mask_sensitive(text) == FilterResult(text=text, found=frozenset())


def test_masking_a_password_twice_changes_nothing() -> None:
    # The mask itself contains the word "CLAVE": on a second pass it must not act as a
    # keyword and take "fácil" (3 words later, after "es") as a password.
    once = mask_sensitive("mi clave es Nimbo2024 y no es fácil")

    assert once.text == "mi clave es [CLAVE OCULTA] y no es fácil"
    assert mask_sensitive(once.text).text == once.text
