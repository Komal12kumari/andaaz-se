"""Finds amounts, durations and temperatures in text, and checks them against what the cook said.

Deterministic. A model is good at writing "fry for 12 minutes" when nobody said so, and asking it not to
is not a guarantee, so everything it writes passes through here. A measurement is supported only if the
same value in the same unit occurs in the evidence, in either script: "दो चम्मच" supports "two spoons".
Units are never converted: "दो चम्मच" does not support "2 tablespoons".

Scope: a number (or number word) next to a unit. Bare counts ("5 pods") are not measurements here.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass


def fold(text: str) -> str:
    """NFC without the Devanagari nukta, so ज़रा and जरा compare equal. Only used for matching."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).replace("़", ""))


_UNITS: dict[str, tuple[str, ...]] = {
    "g": ("g", "gm", "gms", "gr", "gram", "grams", "ग्राम"),
    "kg": ("kg", "kgs", "kilo", "kilos", "kilogram", "kilograms", "किलो", "किलोग्राम"),
    "ml": ("ml", "millilitre", "millilitres", "milliliter", "milliliters", "मिली", "मिलीलीटर"),
    "l": ("l", "litre", "litres", "liter", "liters", "लीटर"),
    "oz": ("oz", "ounce", "ounces"),
    "lb": ("lb", "lbs", "pound", "pounds"),
    "tsp": ("tsp", "tsps", "teaspoon", "teaspoons", "tea spoon", "tea spoons", "टीस्पून"),
    "tbsp": ("tbsp", "tbsps", "tablespoon", "tablespoons", "table spoon", "table spoons", "टेबलस्पून"),
    "cup": ("cup", "cups", "कप"),
    "sec": ("sec", "secs", "second", "seconds", "सेकंड"),
    "min": ("min", "mins", "minute", "minutes", "minat", "मिनट"),
    "hour": ("hr", "hrs", "hour", "hours", "ghanta", "ghante", "घंटा", "घंटे"),
    "degree": ("°c", "°f", "°", "degree", "degrees", "celsius", "fahrenheit", "डिग्री"),
    "whistle": ("whistle", "whistles", "seeti", "seetiyan", "सीटी", "सीटियां"),
    # Vessels and body measures. Countable on camera, but of unknown size.
    "spoon": ("spoon", "spoons", "spoonful", "spoonfuls", "chammach", "chamach", "chamche", "chamcha", "चम्मच", "चमचा", "चमचे"),
    "katori": ("katori", "katoris", "bowl", "bowls", "bowlful", "bowlfuls", "कटोरी", "कटोरा", "कटोरियां"),
    "glass": ("glass", "glasses", "glassful", "glassfuls", "gilaas", "गिलास"),
    "ladle": ("ladle", "ladles", "ladleful", "ladlefuls", "karchhi", "करछी", "कड़छी"),
    "scoop": ("scoop", "scoops", "scoopful", "scoopfuls"),
    "handful": ("handful", "handfuls", "mutthi", "muthi", "मुट्ठी", "मुठ्ठी"),
    "pinch": ("pinch", "pinches", "chutki", "चुटकी"),
}
_UNIT_OF = {fold(word): unit for unit, words in _UNITS.items() for word in words}

VESSELS = frozenset({"spoon", "katori", "glass", "ladle", "scoop", "handful", "pinch"})
STRICT: frozenset[str] = frozenset()  # every measurement needs support
RELATIVE = VESSELS  # "three ladles" describes footage; "300 ml" does not

_NUMBERS: dict[str, float] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "half": 0.5, "quarter": 0.25, "couple": 2,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "saat": 7,
    "aath": 8, "nau": 9, "das": 10, "pandrah": 15, "bees": 20, "tees": 30,
    "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5, "paav": 0.25, "pav": 0.25, "sawa": 1.25, "dedh": 1.5, "dhai": 2.5,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "पंद्रह": 15, "बीस": 20, "तीस": 30,
    "आधा": 0.5, "आधी": 0.5, "आधे": 0.5, "पाव": 0.25, "सवा": 1.25, "डेढ़": 1.5, "ढाई": 2.5,
    "½": 0.5, "¼": 0.25, "¾": 0.75,
}
_NUMBER_OF = {fold(word): value for word, value in _NUMBERS.items()}


def _alternatives(words: Iterable[str]) -> str:
    return "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True))


# \w does not include Devanagari vowel signs, so word edges are spelled out.
_WORD = r"\wऀ-ॿ"
_UNIT = _alternatives(_UNIT_OF)
_DIGITS = r"\d+(?:[.,/]\d+)?"
_NUMBER = rf"(?:{_DIGITS}\s*[½¼¾]?|{_alternatives(_NUMBER_OF)})"
_ARTICLE = r"(?:an?|the)"
_PATTERN = re.compile(
    rf"""(?<![{_WORD}.,/:])
    (?:
        (?P<first>{_NUMBER})
        (?:(?:\s+|-)(?P<second>{_NUMBER}))?                               # "twenty five"
        (?:\s*(?:-|–|—|to|or|se|से|या)\s*(?P<upper>{_NUMBER}))?           # "1-2", "1 to 2"
        (?:\s+{_ARTICLE})?                                                 # "half a cup"
        (?:\s+of(?:\s+{_ARTICLE})?)?                                       # "a couple of", "half of a"
        [\s-]*
        (?:(?:heaped|level|full|closed|small|big|large)\s+)?
        (?P<unit>{_UNIT})
        (?![{_WORD}])
      |
        an?\s+(?:(?:heaped|level|full|closed|small|big|large)\s+)?
        (?:
            (?P<a_unit>{_UNIT})(?=\s+of(?![{_WORD}]))                      # "a cup of milk", not "a cup"
          | (?P<a_time>hours?|minutes?)(?![{_WORD}])                       # "for an hour"
        )
    )""",
    re.IGNORECASE | re.VERBOSE,
)

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _value(token: str) -> float:
    token = token.strip().lower()
    extra = 0.0
    if len(token) > 1 and token[-1] in "½¼¾":
        extra, token = _NUMBER_OF[token[-1]], token[:-1].strip()
    if token in _NUMBER_OF:
        return _NUMBER_OF[token] + extra
    if "/" in token:
        top, bottom = token.split("/")
        return float(top) / float(bottom) if float(bottom) else float("nan")
    return float(token.replace(",", ".")) + extra


@dataclass(frozen=True)
class Measurement:
    unit: str
    value: tuple[float, ...]
    start: int
    end: int


def find(text: str) -> list[Measurement]:
    folded = fold(text).translate(_DEVANAGARI_DIGITS)
    found = []
    for match in _PATTERN.finditer(folded):
        unit_text = match["unit"] or match["a_unit"] or match["a_time"]
        unit = _UNIT_OF[" ".join(unit_text.lower().split())]
        if match["first"] is None:
            value: tuple[float, ...] = (1.0,)
        else:
            first = _value(match["first"])
            if match["second"] is not None:
                second = _value(match["second"])
                first = first + second if first >= 20 and second < 10 else first * second if second < 1 else second
            value = (first,) if match["upper"] is None else (first, _value(match["upper"]))
        found.append(Measurement(unit, value, match.start(), match.end()))
    return found


def unsupported(text: str, evidence: str, allow: frozenset[str]) -> list[Measurement]:
    said = {(m.unit, m.value) for m in find(evidence)}
    return [m for m in find(text) if m.unit not in allow and (m.unit, m.value) not in said]


def _label(unit: str) -> str:
    if unit in ("sec", "min", "hour"):
        return "[time not stated]"
    if unit == "degree":
        return "[temperature not stated]"
    return "[amount not stated]"


def redact(text: str, evidence: str, allow: frozenset[str] = STRICT) -> tuple[str, int]:
    """`text` with every unsupported measurement replaced by a visible placeholder, and how many were replaced."""
    # Offsets are into the folded text, so edit that. Untouched text is returned exactly as given.
    folded = fold(text)
    bad = unsupported(folded, evidence, allow)
    if not bad:
        return text, 0
    for m in reversed(bad):
        folded = folded[: m.start] + _label(m.unit) + folded[m.end :]
    return folded, len(bad)
