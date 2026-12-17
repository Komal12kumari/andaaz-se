"""Finds the moments where a cook says something only the video can explain.

Deterministic, over the word-level transcript, so every moment has the exact time the words were spoken.
Amazon Transcribe returns Hindi in Devanagari and English in Latin script, so both are listed.
"""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.ai.measurements import fold
from app.media.alignment import Transcript, Utterance
from app.models.recipe import MomentKind

_QUANTITY = """
    thoda sa | thodi si | thode se | thora sa | thori si | thoda | thodi | thora | thori | zara sa | zara si | jara sa | jara si
    itna sa | itni si | itna | itni | itne
    andaaz se | andaz se | andaaze se | andaze se
    ek mutthi | ek muthi | mutthi bhar | muthi bhar | ek chutki | chutki bhar | chutki
    swad anusar | swaad anusar | swadanusar
    a little | a bit | this much | that much | to taste | a handful | a pinch | by feel
    थोड़ा सा | थोड़ी सी | थोड़े से | थोड़ा | थोड़ी | ज़रा सा | ज़रा सी
    इतना सा | इतनी सी | इतना | इतनी | इतने
    अंदाज़ से | अंदाज़े से
    एक मुट्ठी | मुट्ठी भर | एक चुटकी | चुटकी भर | चुटकी
    स्वाद अनुसार | स्वादानुसार
"""

_CUE = """
    jab aisa ho jaye | jab aisi ho jaye | aisa ho jaye | aisa ho jae | aisi ho jaye | aisi ho jae | aise ho jaye
    jab aisa | aisa dikhe | aisi dikhe | aise dikhe | aisa ho gaya
    looks like this | look like this | like this
    जब ऐसा हो जाए | जब ऐसी हो जाए | ऐसा हो जाए | ऐसा हो जाये | ऐसी हो जाए | ऐसी हो जाये | ऐसे हो जाएं
    जब ऐसा | ऐसा दिखे | ऐसी दिखे | ऐसे दिखे | ऐसा हो गया
"""


def _key(word: str) -> str:
    """A word reduced to what matters for matching: lower case, no punctuation, no nukta, one kind of nasal dot."""
    word = fold(word).casefold().replace("ँ", "ं")
    return "".join(ch for ch in word if unicodedata.category(ch)[0] in "LMN")


def _compile(block: str, kind: MomentKind) -> list[tuple[tuple[str, ...], MomentKind]]:
    phrases = [p.split() for line in block.strip().splitlines() for p in line.split("|")]
    return [(tuple(_key(w) for w in words), kind) for words in phrases if words]


# Longest first, so "थोड़ा सा" wins over "थोड़ा".
_PATTERNS = sorted(_compile(_QUANTITY, MomentKind.QUANTITY) + _compile(_CUE, MomentKind.CUE), key=lambda p: -len(p[0]))


class Moment(BaseModel):
    id: str
    utterance_id: str
    kind: MomentKind
    phrase: str  # as it was heard
    start_s: float
    end_s: float


@dataclass(frozen=True)
class _Token:
    key: str
    text: str
    start_s: float
    end_s: float


def detect(transcript: Transcript, utterances: Sequence[Utterance], limit: int = 12) -> list[Moment]:
    tokens = [
        _Token(key, word.text, word.start_s, word.end_s)
        for word in transcript.words
        for part in word.text.split()
        if (key := _key(part))
    ]
    found: list[Moment] = []
    i = 0
    while i < len(tokens):
        for keys, kind in _PATTERNS:
            window = tokens[i : i + len(keys)]
            if tuple(t.key for t in window) != keys:
                continue
            owner = _utterance_at(utterances, window[0].start_s)
            if owner is None or _utterance_at(utterances, window[-1].start_s) is not owner:
                continue  # a phrase doesn't straddle two sentences
            heard = " ".join(dict.fromkeys(t.text for t in window)).strip(" .,!?।")
            found.append(Moment(
                id="", utterance_id=owner.id, kind=kind, phrase=heard,
                start_s=window[0].start_s, end_s=window[-1].end_s,
            ))
            i += len(keys)
            break
        else:
            i += 1
    if len(found) > limit:
        found = [found[int((n + 0.5) * len(found) / limit)] for n in range(limit)]
    return [m.model_copy(update={"id": f"m{n:02d}"}) for n, m in enumerate(found, start=1)]


def _utterance_at(utterances: Sequence[Utterance], t: float) -> Utterance | None:
    return next((u for u in utterances if u.start_s - 0.01 <= t <= u.end_s + 0.01), None)
