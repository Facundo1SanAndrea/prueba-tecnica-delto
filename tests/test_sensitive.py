import dataclasses

import pytest

from nimbo.sensitive import FilterResult, _passes_luhn, mask_sensitive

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
