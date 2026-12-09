"""Sensitive data filter: masks card numbers, codes and passwords before text reaches the LLM.

Pure function, no LLM and no channel: it returns the masked text and which kinds of data it
found. Writing the warning for the client is up to the agent or the channel.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

CARD_MASK = "[TARJETA OCULTA]"

# Card number candidates; the Luhn check is done afterwards, in _mask_card.
# Inside a character class re.VERBOSE keeps spaces, so [ -] means "a space or a hyphen".
_CARD = re.compile(
    r"""
    (?<![\d+])                       # left border: no digit right before, and no "+" (a phone)
    (?:
        \d{4}(?:[ -]\d{4}){3}        # 4-4-4-4, separated by a space or a hyphen
        (?P<tail>[ -]\d{1,3})?       # optional final group of 1 to 3 (17 to 19 digits)
      | \d{4}[ -]\d{6}[ -]\d{5}      # 4-6-5 (American Express)
      | \d{13,19}                    # 13 to 19 digits written together
    )
    (?!\d)                           # right border: no digit right after
    """,
    re.VERBOSE,
)

_CARD_SEPARATORS = str.maketrans("", "", " -")

PASSWORD_MASK = "[CLAVE OCULTA]"

# "mi clave es X", "contraseña: X", "mi clave de home banking es X": the word after the
# connector is the password. Only that word is replaced; the prefix is kept as it was.
_PASSWORD = re.compile(
    r"""
    (?P<prefix>
        (?<!\[)                          # not the word inside a mask already in place
        \b(?:clave|contrase[nñ]a|password)
        (?:\s+[^\s.?!:=]+){0,3}?         # up to 3 words in between, none crossing . ? !
        (?:\s+es\s+|\s*[:=]\s*)          # connector: "es", ":" or "="
    )
    (?P<secret>[^\s\[.,;:!?][^\s]*?)     # the password: no spaces, never starts with "["
    (?=[.,;:!?]*(?:\s|$))                # final punctuation stays out of the mask
    """,
    re.VERBOSE | re.IGNORECASE,
)

CODE_MASK = "[CÓDIGO OCULTO]"

# A context word and its window: the (up to) 5 words after it. The window is read in a
# lookahead, so only the context word is consumed and a context word inside the window
# ("el cvv es 123 y el pin es 4567") opens its own window too.
_CODE_CONTEXT = re.compile(
    r"""
    (?<!\[)                                  # not the word inside a mask already in place
    \b(?:cvv|cvc|sms|(?:c[oó]digo|token|pin|clave)s?)   # optional plural: "los códigos son ..."
    (?=
        (?P<window>
            (?:
                [\s,;:=]+                    # separator before each word
                (?:[^\s.?!]|\.(?=\d))+       # a word; a . ? ! ends it, but not the dot of 1.500
            ){1,5}
        )
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)

# A code inside the window: 3 to 8 digits, as a whole word, and not part of an amount.
_CODE_NUMBER = re.compile(
    r"""
    (?<!\w)(?<!\d[.,])                       # left border: no letter or digit, no "1." or "1,"
    \d{3,8}
    (?!\w)(?![.,]\d)                         # right border: no letter or digit, no ".5" or ",5"
    """,
    re.VERBOSE,
)


class SensitiveKind(StrEnum):
    CARD = "card"
    CODE = "code"
    PASSWORD = "password"


@dataclass(frozen=True)
class FilterResult:
    text: str
    found: frozenset[SensitiveKind]


def mask_sensitive(text: str) -> FilterResult:
    """Return the text with sensitive data masked and the kinds found."""
    found: set[SensitiveKind] = set()
    text = _CARD.sub(lambda match: _mask_card(match, found), text)
    text = _PASSWORD.sub(lambda match: _mask_password(match, found), text)
    text = _mask_codes(text, found)
    return FilterResult(text=text, found=frozenset(found))


def _mask_card(match: re.Match[str], found: set[SensitiveKind]) -> str:
    """Mask a card candidate if it passes Luhn; otherwise leave it as it was.

    A 4-4-4-4 card followed by a short number ("4111 1111 1111 1111 123", a CVV with no
    context word) matches as 19 digits and fails Luhn. In that case the 16 digits are checked
    without the final group, so the card is not let through.
    """
    candidate = match.group()
    if _passes_luhn(candidate.translate(_CARD_SEPARATORS)):
        found.add(SensitiveKind.CARD)
        return CARD_MASK
    tail = match.group("tail")
    if tail and _passes_luhn(candidate.removesuffix(tail).translate(_CARD_SEPARATORS)):
        found.add(SensitiveKind.CARD)
        return CARD_MASK + tail
    return candidate


def _mask_password(match: re.Match[str], found: set[SensitiveKind]) -> str:
    found.add(SensitiveKind.PASSWORD)
    return match.group("prefix") + PASSWORD_MASK


def _mask_codes(text: str, found: set[SensitiveKind]) -> str:
    """Mask every code number inside the window of a context word.

    Windows can overlap, so the positions of the numbers are collected from all of them
    first (a set, so a number seen by two windows counts once) and replaced at the end,
    from right to left, so each replacement does not move the positions still pending.
    """
    spans: set[tuple[int, int]] = set()
    for context in _CODE_CONTEXT.finditer(text):
        offset = context.start("window")
        for number in _CODE_NUMBER.finditer(context.group("window")):
            spans.add((offset + number.start(), offset + number.end()))
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + CODE_MASK + text[end:]
    if spans:
        found.add(SensitiveKind.CODE)
    return text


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
