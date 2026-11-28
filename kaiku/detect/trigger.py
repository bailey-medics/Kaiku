"""Find each "Kaiku issue" in the timeline.

Whisper sometimes mishears the name, so "Kaiku" is matched loosely: any word
within a small edit distance of it, such as "Kaiko", "Kiku" or "Kyku", or two
words that run together into one, such as "Kai koo". The next word, from the
same speaker, must be "issue". Only this phrase counts: Kaiku never guesses
at a request from general conversation.
"""

import re
from dataclasses import dataclass

from kaiku.transcribe.timeline import TimedWord

NAME = "kaiku"

# The most single-letter edits a heard word may be from "kaiku" and still count.
MAX_EDITS = 2

# Shorter words are too easily within reach of "kaiku" by chance.
MIN_LENGTH = 3


@dataclass(frozen=True)
class Trigger:
    speaker: str
    at: float
    heard: str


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


def is_issue(word: TimedWord) -> bool:
    return normalise(word.text) in ("issue", "issues")


def find_triggers(timeline: list[TimedWord]) -> list[Trigger]:
    """Each "Kaiku issue", with who said it and when, in meeting time."""
    by_speaker: dict[str, list[TimedWord]] = {}
    for word in timeline:
        by_speaker.setdefault(word.speaker, []).append(word)

    triggers: list[Trigger] = []

    for speaker, words in by_speaker.items():
        for i, word in enumerate(words):
            one = normalise(word.text)

            if i + 1 < len(words) and sounds_like_name(one) and is_issue(words[i + 1]):
                triggers.append(Trigger(speaker=speaker, at=word.at, heard=word.text))
                continue

            if i + 2 < len(words) and is_issue(words[i + 2]):
                second = normalise(words[i + 1].text)
                two = one + second
                # A second word that already sounds like the name is caught on its own
                # turn, so joining it to the word before would count it twice.
                if not sounds_like_name(second) and sounds_like_name(two):
                    heard = f"{word.text} {words[i + 1].text}"
                    triggers.append(Trigger(speaker=speaker, at=word.at, heard=heard))

    triggers.sort(key=lambda trigger: trigger.at)

    return triggers
