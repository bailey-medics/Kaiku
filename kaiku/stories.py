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
from typing import Any

from kaiku.detect.check import CheckError
from kaiku.detect.requests import Line, as_lines
from kaiku.detect.trigger import StoryNote, StorySpan
from kaiku.transcribe.timeline import TimedWord

STORIES_FILE = "stories.json"
STORIES_FOLDER = "stories"

# The headings procedure-story.md sets, in its order.
HEADINGS = (
    "Who was speaking",
    "How they work now",
    "What gets in the way",
    "How they would like to work",
    "User stories",
    "What was left unclear",
)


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


def story_path(folder: Path, number: int) -> Path:
    return folder / STORIES_FOLDER / f"{number}.md"


def read_stories(folder: Path) -> list[dict[str, Any]]:
    """The stories in stories.json, or a CheckError when there is no file."""
    path = folder / STORIES_FILE
    if not path.is_file():
        raise CheckError(f"{folder} has no {STORIES_FILE}, so it has no user stories.")

    stories: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["stories"]

    return stories


def check_story(path: Path) -> None:
    """Check one story has a title, then each heading in order with text under it."""
    name = f"{STORIES_FOLDER}/{path.name}"
    if not path.is_file():
        raise CheckError(f"{name} is missing.")

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
        raise CheckError(f'{name} must open with a title, such as "# Recording home visits".')

    found: list[str] = []
    written: dict[str, bool] = {}
    for line in lines[1:]:
        if line.startswith("## "):
            found.append(line[3:].strip())
        elif found and line.strip():
            written[found[-1]] = True

    for heading in HEADINGS:
        if heading not in found:
            raise CheckError(f'{name}: the heading "## {heading}" is missing.')

    if tuple(found) != HEADINGS:
        raise CheckError(f"{name}: it must have only the six headings, once each, in order.")

    for heading in HEADINGS:
        if not written.get(heading):
            raise CheckError(f'{name}: "## {heading}" has nothing under it.')


def check_stories(folder: Path) -> list[Path]:
    """Check there is one good story for each in stories.json, and nothing else."""
    paths = [story_path(folder, int(story["number"])) for story in read_stories(folder)]

    for path in paths:
        check_story(path)

    expected = {path.name for path in paths}
    for path in sorted((folder / STORIES_FOLDER).iterdir()):
        if path.name not in expected:
            raise CheckError(f"{STORIES_FOLDER}/{path.name} is not a story in {STORIES_FILE}.")

    return paths
