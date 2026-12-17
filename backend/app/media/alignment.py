"""Temporal alignment: deciding which moments of video are evidence for which spoken words.

No I/O and no models here. Input is timed words and scene boundaries; output is, for each utterance,
a time window and the exact timestamps worth looking at.

The rules come from how people talk while they cook:
- "itna daalo" (add this much) is meaningless without the frame at the instant "itna" is said, so
  pointing words are anchors and get frames of their own.
- Hands lag speech. "Now add the ghee" is often said before the ghee goes in, so the window extends
  further after an utterance than before it.
- A hard cut ends the evidence. Footage from another shot says nothing about these words.
"""

import unicodedata
from dataclasses import dataclass

from pydantic import BaseModel

PAUSE_S = 0.7
MAX_UTTERANCE_S = 12.0
LEAD_S = 1.0
LAG_S = 2.5
# How long after a pointing word the thing pointed at is usually clearest.
POINT_FOLLOW_S = 0.6
MAX_FRAMES_PER_UTTERANCE = 5
MIN_FRAME_GAP_S = 0.3

POINTING_WORDS = {
    # Hindi
    "इतना", "इतनी", "इतने", "इत्ता", "इत्ती", "ऐसा", "ऐसी", "ऐसे", "यह", "ये", "यहाँ", "यहां", "देखो", "देखिए", "बस",
    # Romanised
    "itna", "itni", "itne", "itta", "itti", "aisa", "aisi", "aise", "yeh", "ye", "yahan", "dekho", "dekhiye", "bas",
    # English
    "this", "these", "here", "that's", "look", "see",
}
SENTENCE_END = {".", "?", "!", "।"}


class Word(BaseModel):
    text: str
    start_s: float
    end_s: float


class Transcript(BaseModel):
    words: list[Word]


class Utterance(BaseModel):
    id: str
    text: str
    start_s: float
    end_s: float
    window_start_s: float
    window_end_s: float
    anchors: list[float]  # midpoints of pointing words
    frame_times: list[float]


def _normalise(word: str) -> str:
    word = unicodedata.normalize("NFC", word).casefold().replace("’", "'")
    return word.strip(".,?!।\"'“”:;()…-")


@dataclass
class _Group:
    words: list[Word]

    @property
    def start(self) -> float:
        return self.words[0].start_s

    @property
    def end(self) -> float:
        return max(w.end_s for w in self.words)


def _split(words: list[Word]) -> list[_Group]:
    groups: list[_Group] = []
    for word in sorted(words, key=lambda w: w.start_s):
        current = groups[-1] if groups else None
        if (
            current is None
            or word.start_s - current.end >= PAUSE_S
            or current.words[-1].text[-1:] in SENTENCE_END
            or word.end_s - current.start > MAX_UTTERANCE_S
        ):
            groups.append(_Group([word]))
        else:
            current.words.append(word)
    return groups


def _window(group: _Group, previous: _Group | None, following: _Group | None,
            cuts: list[float], duration: float) -> tuple[float, float]:
    start = max(0.0, group.start - LEAD_S)
    if previous:
        start = max(start, previous.end)
    end = min(duration, group.end + LAG_S)
    if following:
        # A little overlap with the next utterance is fine; most of its footage belongs to it.
        end = min(end, following.start + 0.5)
    end = max(end, min(duration, group.end))

    for cut in cuts:
        if start < cut <= group.start:
            start = cut
        elif group.end <= cut < end:
            end = max(group.end, cut - 0.1)
    return round(min(start, group.start), 2), round(end, 2)


def _frame_times(group: _Group, anchors: list[float], start: float, end: float) -> list[float]:
    # In priority order. When there are more candidates than slots, the earliest listed survive.
    candidates: list[float] = []
    for anchor in anchors:
        candidates += [anchor, min(end, anchor + POINT_FOLLOW_S)]
    candidates += [(group.start + group.end) / 2, (group.end + end) / 2, start, end]

    chosen: list[float] = []
    for t in candidates:
        t = round(min(max(t, start), end), 1)
        if len(chosen) < MAX_FRAMES_PER_UTTERANCE and all(abs(t - c) >= MIN_FRAME_GAP_S for c in chosen):
            chosen.append(t)
    return sorted(chosen)


def align(transcript: Transcript, scene_starts: list[float], duration_s: float) -> list[Utterance]:
    words = [w for w in transcript.words if w.text.strip() and w.start_s < duration_s]
    groups = _split(words)
    cuts = sorted(t for t in scene_starts if t > 0)

    utterances = []
    for i, group in enumerate(groups):
        start, end = _window(
            group, groups[i - 1] if i else None, groups[i + 1] if i + 1 < len(groups) else None, cuts, duration_s
        )
        anchors = [
            round((w.start_s + w.end_s) / 2, 2) for w in group.words if _normalise(w.text) in POINTING_WORDS
        ]
        group_end = round(min(group.end, duration_s), 2)
        utterances.append(Utterance(
            id=f"u{i + 1:03d}",
            text=" ".join(w.text for w in group.words),
            start_s=round(group.start, 2),
            end_s=max(group_end, round(group.start + 0.01, 2)),
            window_start_s=start,
            window_end_s=max(end, group_end),
            anchors=anchors,
            frame_times=_frame_times(group, anchors, start, max(end, group_end)),
        ))
    return utterances
