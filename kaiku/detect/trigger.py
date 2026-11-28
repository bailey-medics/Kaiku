"""Find each "Kaiku issue" in the timeline.

Whisper sometimes mishears the name, so "Kaiku" is matched loosely: any word
within a small edit distance of it, such as "Kaiko", "Kiku" or "Kyku", or two
words that run together into one, such as "Kai koo". The next word, from the
same speaker, says what kind of request it is: "issue" in any meeting, and
"action" or "done" in a business meeting too. Only these phrases count:
Kaiku never guesses at a request from general conversation.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from kaiku.settings import Purpose
from kaiku.transcribe.timeline import TimedWord

NAME = "kaiku"

# The most single-letter edits a heard word may be from "kaiku" and still count.
MAX_EDITS = 2

# Shorter words are too easily within reach of "kaiku" by chance.
MIN_LENGTH = 3

Kind = Literal["issue", "action", "done"]

# The kinds each purpose listens for.
KINDS: dict[Purpose, tuple[Kind, ...]] = {
    "dev": ("issue",),
    "business": ("issue", "action", "done"),
}

# The words heard as each kind, plurals included.
SPOKEN: dict[Kind, tuple[str, ...]] = {
    "issue": ("issue", "issues"),
    "action": ("action", "actions"),
    "done": ("done",),
}


@dataclass(frozen=True)
class Trigger:
    speaker: str
    at: float
    heard: str
    kind: Kind = "issue"


def normalise(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def edit_distance(first: str, second: str) -> int:
    previous = list(range(len(second) + 1))

    for i, a in enumerate(first, start=1):
        current = [i]
        for j, b in enumerate(second, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a != b)))
        previous = current

    return previous[-1]


def sounds_like_name(heard: str) -> bool:
    return len(heard) >= MIN_LENGTH and edit_distance(heard, NAME) <= MAX_EDITS


def kind_of(word: TimedWord, kinds: Sequence[Kind]) -> Kind | None:
    """The kind a word after the name says, if it is one listened for."""
    heard = normalise(word.text)
    for kind in kinds:
        if heard in SPOKEN[kind]:
            return kind

    return None


def find_triggers(timeline: list[TimedWord], kinds: Sequence[Kind] = ("issue",)) -> list[Trigger]:
    """Each "Kaiku <kind>", with who said it, when in meeting time, and its kind."""
    by_speaker: dict[str, list[TimedWord]] = {}
    for word in timeline:
        by_speaker.setdefault(word.speaker, []).append(word)

    triggers: list[Trigger] = []

    for speaker, words in by_speaker.items():
        for i, word in enumerate(words):
            one = normalise(word.text)

            kind = kind_of(words[i + 1], kinds) if i + 1 < len(words) else None
            if kind is not None and sounds_like_name(one):
                triggers.append(Trigger(speaker=speaker, at=word.at, heard=word.text, kind=kind))
                continue

            kind = kind_of(words[i + 2], kinds) if i + 2 < len(words) else None
            if kind is not None:
                second = normalise(words[i + 1].text)
                two = one + second
                # A second word that already sounds like the name is caught on its own
                # turn, so joining it to the word before would count it twice.
                if not sounds_like_name(second) and sounds_like_name(two):
                    heard = f"{word.text} {words[i + 1].text}"
                    triggers.append(Trigger(speaker=speaker, at=word.at, heard=heard, kind=kind))

    triggers.sort(key=lambda trigger: trigger.at)

    return triggers
