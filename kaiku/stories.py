"""User stories: what was said between a story's start and its stop.

stories.json holds each story's own words, for Claude to write up. They are
cut word by word, not line by line, because one line can be a long speech
that runs past the start or the stop. Stories are private: they stay in the
meeting folder and are never published.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from kaiku.detect.requests import Line, as_lines
from kaiku.detect.trigger import StoryNote, StorySpan
from kaiku.transcribe.timeline import TimedWord

STORIES_FILE = "stories.json"


@dataclass(frozen=True)
class Story:
    """A story's span, and what every speaker said inside it."""

    span: StorySpan
    lines: tuple[Line, ...]


def story_words(span: StorySpan, timeline: Sequence[TimedWord]) -> list[TimedWord]:
    """The words after the start phrase, and before the stop phrase if there is one."""
    open_ended = span.ended == "session ended"

    return [
        word
        for word in timeline
        if word.at >= span.starts_at and (open_ended or word.at < span.ends_at)
    ]


def tell_stories(
    spans: Sequence[StorySpan], timeline: Sequence[TimedWord]
) -> tuple[list[Story], list[StoryNote]]:
    """Each span with its lines, and a note for each one in which nothing was said."""
    stories: list[Story] = []
    empty: list[StoryNote] = []

    for span in spans:
        lines = as_lines(story_words(span, timeline))
        if lines:
            stories.append(Story(span, tuple(lines)))
        else:
            empty.append(StoryNote(span.started_by, span.at, "story-start", "nothing was said"))

    return stories, empty


def write_stories(
    folder: Path, stories: Sequence[Story], notes: Sequence[StoryNote]
) -> Path | None:
    """Write stories.json. With no stories there is no file, not even an old one."""
    path = folder / STORIES_FILE

    if not stories:
        path.unlink(missing_ok=True)
        return None

    entries = []
    for story in stories:
        span = story.span
        entries.append(
            {
                "number": span.number,
                "started_by": span.started_by,
                "at": round(span.at, 2),
                "ends_at": round(span.ends_at, 2),
                "ended": span.ended,
                "lines": [
                    {"speaker": line.speaker, "at": round(line.at, 2), "text": line.text}
                    for line in story.lines
                ],
            }
        )

    ignored = [{**asdict(note), "at": round(note.at, 2)} for note in notes]
    content = json.dumps({"stories": entries, "ignored": ignored}, indent=1)
    path.write_text(content, encoding="utf-8")

    return path
