"""FAQ search: splits the FAQ into sections and finds the ones that answer a question."""

import re
import unicodedata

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
