"""Find each "Kaiku issue" in the timeline.

Whisper sometimes mishears the name, so "Kaiku" is matched loosely: any word
within a small edit distance of it, such as "Kaiko", "Kiku" or "Kyku", or two
words that run together into one, such as "Kai koo". The next word, from the
same speaker, says what kind of request it is: "issue" in any meeting, and
"action" or "done" in a business meeting too. Only these phrases count:
Kaiku never guesses at a request from general conversation.

A user story has a start and a stop, each a phrase of several words after
the name, such as "Kaiku, start user story build". `story_spans()` pairs
them into the stretches of the meeting that are stories.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal

from kaiku.settings import Purpose
from kaiku.transcribe.timeline import TimedWord

NAME = "kaiku"

# The most single-letter edits a heard word may be from "kaiku" and still count.
MAX_EDITS = 2

# Shorter words are too easily within reach of "kaiku" by chance.
MIN_LENGTH = 3

Kind = Literal["issue", "action", "done", "story-start", "story-stop"]

# The kinds each purpose listens for.
KINDS: dict[Purpose, tuple[Kind, ...]] = {
    "dev": ("issue", "story-start", "story-stop"),
    "business": ("issue", "action", "done", "story-start", "story-stop"),
}

# The kinds that mark out a story, rather than ask for something.
STORY_KINDS: tuple[Kind, ...] = ("story-start", "story-stop")

# The words heard as each kind that is one word, plurals included.
SPOKEN: dict[Kind, tuple[str, ...]] = {
    "issue": ("issue", "issues"),
    "action": ("action", "actions"),
    "done": ("done",),
}

# The first word after the name for each kind that is a whole phrase.
STORY_VERBS: dict[Kind, tuple[str, ...]] = {
    "story-start": ("start",),
    "story-stop": ("stop", "end"),
}

STORY = ("story", "stories")
JOINED_STORY = ("userstory", "userstories")
BUILD = ("build", "builds", "building")
ARTICLES = ("a", "the", "this")

# The most words a phrase takes, as in "start the build the user story".
LONGEST_PHRASE = 6

Ending = Literal["stopped", "session ended"]
Ignored = Literal[
    "a story was already open",
    "no story was open",
    "not allowed to start a story",
    "nothing was said",
]


@dataclass(frozen=True)
class Trigger:
    speaker: str
    at: float
    heard: str
    kind: Kind = "issue"
    # When a story's phrase ends, so the phrase is left out of the story.
    phrase_end: float | None = None


@dataclass(frozen=True)
class StorySpan:
    """One story: what was said from starts_at, up to but not including ends_at."""

    number: int
    started_by: str
    at: float
    starts_at: float
    ends_at: float
    ended: Ending


@dataclass(frozen=True)
class StoryNote:
    """A start or a stop that was heard and ignored, and why."""

    speaker: str
    at: float
    kind: Kind
    reason: Ignored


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
        if heard in SPOKEN.get(kind, ()):
            return kind

    return None


def _after_article(heard: Sequence[str], i: int) -> int:
    """The place after an article at i, or i itself when there is none."""
    return i + 1 if i < len(heard) and heard[i] in ARTICLES else i


def _after_build(heard: Sequence[str], i: int) -> int | None:
    """The place after "build", or None when it is not what comes next."""
    i = _after_article(heard, i)

    return i + 1 if i < len(heard) and heard[i] in BUILD else None


def _after_story(heard: Sequence[str], i: int) -> int | None:
    """The place after "user story", or None when it is not what comes next."""
    i = _after_article(heard, i)

    if i < len(heard) and heard[i] in JOINED_STORY:
        return i + 1

    if i + 1 < len(heard) and heard[i] == "user" and heard[i + 1] in STORY:
        return i + 2

    return None


def story_phrase(words: Sequence[TimedWord], kinds: Sequence[Kind]) -> tuple[Kind, int] | None:
    """The story kind the words begin with, and how many of them it takes.

    "build" may come before or after "user story". A start needs it. A stop
    does not, so one missed word cannot leave a story running.
    """
    heard = [normalise(word.text) for word in words[:LONGEST_PHRASE]]
    if not heard:
        return None

    for kind, verbs in STORY_VERBS.items():
        if kind not in kinds or heard[0] not in verbs:
            continue

        built = _after_build(heard, 1)
        story = _after_story(heard, built if built is not None else 1)
        if story is None:
            return None

        if built is not None:
            return kind, story

        built = _after_build(heard, story)
        if built is not None:
            return kind, built

        return (kind, story) if kind == "story-stop" else None

    return None


def _trigger_after_name(
    name: Sequence[TimedWord], rest: Sequence[TimedWord], kinds: Sequence[Kind]
) -> Trigger | None:
    """The trigger made by the name's words and what the same speaker said next."""
    if not rest:
        return None

    speaker, at = name[0].speaker, name[0].at
    heard = " ".join(word.text for word in name)

    kind = kind_of(rest[0], kinds)
    if kind is not None:
        return Trigger(speaker=speaker, at=at, heard=heard, kind=kind)

    phrase = story_phrase(rest, kinds)
    if phrase is not None:
        kind, count = phrase
        return Trigger(speaker, at, heard, kind, phrase_end=rest[count - 1].end)

    return None


def find_triggers(timeline: list[TimedWord], kinds: Sequence[Kind] = ("issue",)) -> list[Trigger]:
    """Each "Kaiku <kind>", with who said it, when in meeting time, and its kind."""
    by_speaker: dict[str, list[TimedWord]] = {}
    for word in timeline:
        by_speaker.setdefault(word.speaker, []).append(word)

    triggers: list[Trigger] = []

    for words in by_speaker.values():
        for i, word in enumerate(words):
            one = normalise(word.text)

            if sounds_like_name(one):
                trigger = _trigger_after_name(
                    words[i : i + 1], words[i + 1 : i + 1 + LONGEST_PHRASE], kinds
                )
                if trigger is not None:
                    triggers.append(trigger)
                    continue

            if i + 1 < len(words):
                second = normalise(words[i + 1].text)
                # A second word that already sounds like the name is caught on its own
                # turn, so joining it to the word before would count it twice.
                if not sounds_like_name(second) and sounds_like_name(one + second):
                    trigger = _trigger_after_name(
                        words[i : i + 2], words[i + 2 : i + 2 + LONGEST_PHRASE], kinds
                    )
                    if trigger is not None:
                        triggers.append(trigger)

    triggers.sort(key=lambda trigger: trigger.at)

    return triggers


def story_spans(
    triggers: Sequence[Trigger], timeline: Sequence[TimedWord], starters: Collection[str]
) -> tuple[list[StorySpan], list[StoryNote]]:
    """The stories in a meeting, and each start or stop that was ignored.

    Only the speakers in starters may start a story, and anyone may stop
    one. A story with no stop runs to the last word of the meeting.
    """
    spans: list[StorySpan] = []
    notes: list[StoryNote] = []
    opened: Trigger | None = None

    def close(start: Trigger, ends_at: float, ended: Ending) -> None:
        starts_at = start.phrase_end if start.phrase_end is not None else start.at
        spans.append(
            StorySpan(
                number=len(spans) + 1,
                started_by=start.speaker,
                at=start.at,
                starts_at=starts_at,
                ends_at=max(starts_at, ends_at),
                ended=ended,
            )
        )

    def ignore(trigger: Trigger, reason: Ignored) -> None:
        notes.append(StoryNote(trigger.speaker, trigger.at, trigger.kind, reason))

    for trigger in sorted(triggers, key=lambda trigger: trigger.at):
        if trigger.kind == "story-start":
            if trigger.speaker not in starters:
                ignore(trigger, "not allowed to start a story")
            elif opened is not None:
                ignore(trigger, "a story was already open")
            else:
                opened = trigger
        elif trigger.kind == "story-stop":
            if opened is None:
                ignore(trigger, "no story was open")
            else:
                close(opened, trigger.at, "stopped")
                opened = None

    if opened is not None:
        close(opened, max((word.end for word in timeline), default=opened.at), "session ended")

    return spans, notes
