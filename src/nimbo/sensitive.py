"""Sensitive data filter: masks card numbers, codes and passwords before text reaches the LLM.

Pure function, no LLM and no channel: it returns the masked text and which kinds of data it
found. Writing the warning for the client is up to the agent or the channel.
"""

from dataclasses import dataclass
from enum import StrEnum


class SensitiveKind(StrEnum):
    CARD = "card"
    CODE = "code"
    PASSWORD = "password"


@dataclass(frozen=True)
class FilterResult:
    text: str
    found: frozenset[SensitiveKind]


def mask_sensitive(text: str) -> FilterResult:
    """Return the text with sensitive data masked and the kinds found (no rules yet)."""
    return FilterResult(text=text, found=frozenset())


def _passes_luhn(digits: str) -> bool:
    """Luhn check digit, used by card numbers. `digits` must contain only digits.

    From the rightmost digit, every second digit is doubled (subtracting 9 if the double
    is greater than 9) and everything is added up; the number is valid if the total ends in 0.
    """
    total = 0
    for position, char in enumerate(reversed(digits)):
        digit = int(char)
        if position % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0
