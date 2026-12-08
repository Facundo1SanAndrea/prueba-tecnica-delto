"""FAQ search: splits the FAQ into sections and finds the ones that answer a question."""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from nimbo.config import data_dir

FAQ_DIRNAME = "faq"

# A level 1 or level 2 heading: "# Tarjetas", "## Pérdida o robo". Deeper
# headings ("### ...") are not cuts and stay in the text of their section.
_HEADING = re.compile(r"^(?P<marks>#{1,2})\s+(?P<title>.+?)\s*$")

# Generic Spanish words that say nothing about the topic of a question:
# articles, prepositions, pronouns, conjunctions, question words and common
# forms of ser, estar, haber, tener, hacer, poder and querer. Written without
# accents because they are compared after normalizing. Never add a word here
# just to make one particular question work.
STOPWORDS = frozenset(
    """
    el la lo los las un una unos unas al del
    a ante con contra de desde en entre hacia hasta para por segun sin sobre tras
    y e o u ni pero que si no porque
    yo me mi mis te tu tus vos se su sus nos nuestro nuestra nuestros nuestras
    le les ella ellos ellas usted ustedes
    este esta esto estos estas ese esa eso esos esas
    cual cuales quien quienes como cuando donde cuanto cuanta cuantos cuantas
    es son sos soy ser era fue sea
    estoy estas estan estar
    hay ha han he haber
    tengo tiene tienen tenes tener
    hago hace hacen haces hacer
    puedo puede pueden podes poder
    quiero quiere quieren queres querer
    """.split()  # noqa: SIM905 - one line per group is easier to review than a list literal
)

# A suffix is only removed if at least this many letters remain: "robo" -> "rob",
# but "oro" stays "oro" instead of becoming "or".
MIN_ROOT_LENGTH = 3

# Common Spanish endings: nouns made from verbs, past tenses, gerunds,
# participles, infinitives, plurals and final vowels. Tried longest first, and
# only one is removed per word.
_SUFFIXES = sorted(
    [
        "aciones", "iciones", "encias", "ancias",
        "acion", "icion", "encia", "ancia",
        "ieron", "aron", "iendo", "ando", "aste", "iste", "aban",
        "ados", "adas", "idos", "idas", "ado", "ada", "ido", "ida",
        "ar", "er", "ir", "as", "es", "os",
        "a", "e", "o", "i", "s",
    ],
    key=len,
    reverse=True,
)  # fmt: skip

# Object pronouns attached to the end of a verb: "bloquea|la", "bloquear|lo".
# "le" and "les" are left out on purpose: plurals like "sucursales" would lose
# "les" while the singular "sucursal" would not, and they would stop matching.
_ENCLITIC_PRONOUN = re.compile(r"^(?P<verb>\w{3,}[aeir])(?:las|los|la|lo)$")

_TOKEN = re.compile(r"[a-z0-9]+")


def terms(text: str) -> set[str]:
    """Return the distinct search terms of a text.

    The same function is used for the questions and for the FAQ sections, so
    both sides are always compared in the same way: lowercase, without
    accents, without stopwords and with a simple suffix removal.
    """
    words = _TOKEN.findall(_strip_accents(text.lower()))
    return {_stem(word) for word in words if word not in STOPWORDS}


def read_faq_files(faq_dir: Path | None = None) -> list[tuple[str, str]]:
    """Return (file name, content) for every .md file, ordered by file name.

    By default reads the "faq" folder inside the configured data folder.
    Raises FileNotFoundError, naming the folder, if it does not exist or has
    no .md files: an FAQ that failed to load must not look like an empty one.
    """
    if faq_dir is None:
        faq_dir = data_dir() / FAQ_DIRNAME
    if not faq_dir.is_dir():
        raise FileNotFoundError(f"FAQ folder not found: {faq_dir}")
    # Sorted by the name as text, so the order (used to break ties between
    # results) is the same on every operating system.
    paths = sorted(faq_dir.glob("*.md"), key=lambda path: path.name)
    if not paths:
        raise FileNotFoundError(f"FAQ folder has no .md files: {faq_dir}")
    # Explicit UTF-8: on Windows the default encoding may not be, and the
    # accents would come out wrong. "utf-8-sig" also drops a leading BOM
    # (PowerShell 5.1 and some Windows editors add one); without that,
    # "﻿# Title" would not be read as a heading. read_text turns \r\n
    # line endings into \n.
    return [(path.name, path.read_text(encoding="utf-8-sig")) for path in paths]


def split_sections(file_name: str, markdown: str) -> list[tuple[str, str]]:
    """Split one FAQ document into (title, text) sections at its # and ## headings.

    A ## section is titled with the document title in front: "Tarjetas > Pérdida
    o robo". A document without a # line uses the file name without extension
    as its title. The text does not repeat the heading, keeps tables and lists
    as they are, and sections with no text are left out.
    """
    document_title = Path(file_name).stem
    title = document_title
    lines: list[str] = []
    sections: list[tuple[str, str]] = []
    for line in markdown.splitlines():
        heading = _HEADING.match(line)
        if heading is None:
            lines.append(line)
            continue
        _add_section(sections, title, lines)
        if heading["marks"] == "#":
            document_title = title = heading["title"]
        else:
            title = f"{document_title} > {heading['title']}"
        lines = []
    _add_section(sections, title, lines)
    return sections


@dataclass(frozen=True)
class _IndexedSection:
    """A section ready to be searched, with its terms computed once.

    Internal: it has no score. A search turns it into a result with its score.
    """

    source: str  # file name, e.g. "tarjetas.md"
    title: str
    text: str
    title_terms: frozenset[str]
    text_terms: frozenset[str]


def _index_faq(faq_dir: Path | None = None) -> list[_IndexedSection]:
    """Read and split the FAQ, and compute the terms of each section once."""
    return [
        _IndexedSection(
            source=file_name,
            title=title,
            text=text,
            # Kept apart because a term in the title weighs more.
            title_terms=frozenset(terms(title)),
            text_terms=frozenset(terms(text)),
        )
        for file_name, markdown in read_faq_files(faq_dir)
        for title, text in split_sections(file_name, markdown)
    ]


def _add_section(sections: list[tuple[str, str]], title: str, lines: list[str]) -> None:
    text = "\n".join(lines).strip()
    if text:
        sections.append((title, text))


def _strip_accents(text: str) -> str:
    """Remove accents: "pérdida" -> "perdida". The ñ also loses its tilde ("año" -> "ano")."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _stem(word: str) -> str:
    """Reduce a word to an approximate root: "robaron" and "robo" both give "rob".

    First an object pronoun attached to a verb is removed ("bloqueala" ->
    "bloquea"); then the longest known suffix that leaves at least
    MIN_ROOT_LENGTH letters. Numbers never end in a suffix, so they stay whole.
    """
    if match := _ENCLITIC_PRONOUN.match(word):
        word = match["verb"]
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= MIN_ROOT_LENGTH:
            return word[: -len(suffix)]
    return word
