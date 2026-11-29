"""User stories: what was said between a story's start and its stop.

stories.json holds each story's own words, for Claude to write up. They are
cut word by word, not line by line, because one line can be a long speech
that runs past the start or the stop. Stories are private: they stay in the
meeting folder and are never published.

A story can show what a speaker had on screen. Its frames are kept in
story-frames/, apart from the story, so they can be deleted before it is.
"""

import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kaiku.detect.check import CheckError
from kaiku.detect.requests import Line
from kaiku.detect.trigger import StoryNote, StorySpan
from kaiku.frames import FramesError, extract_frame
from kaiku.meeting import MANIFEST, load_meeting
from kaiku.transcribe.timeline import TimedWord

STORIES_FILE = "stories.json"
STORIES_FOLDER = "stories"
FRAMES_FOLDER = "story-frames"

# A line ends with its sentence, or after this many words, so its time is
# close to the moment anything in it was said.
LINE_WORDS = 15

# How a story shows a frame, on a line of its own, and what must follow it.
FRAME_LINK = re.compile(r"!\[([^\]]*)\]\(\.\./story-frames/(\d+)-(\d+)\.png\)")
ON_SCREEN = "On screen:"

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


def story_lines(words: Sequence[TimedWord]) -> list[Line]:
    """Words grouped into lines, one for each speaker's sentence or part of one."""
    lines: list[Line] = []
    texts: list[str] = []

    for word in words:
        same = bool(lines) and lines[-1].speaker == word.speaker
        ended = len(texts) >= LINE_WORDS or (bool(texts) and texts[-1].endswith((".", "?", "!")))

        if same and not ended:
            texts.append(word.text)
            lines[-1] = Line(word.speaker, lines[-1].at, " ".join(texts))
        else:
            texts = [word.text]
            lines.append(Line(word.speaker, word.at, word.text))

    return lines


def tell_stories(
    spans: Sequence[StorySpan], timeline: Sequence[TimedWord]
) -> tuple[list[Story], list[StoryNote]]:
    """Each span with its lines, and a note for each one in which nothing was said."""
    stories: list[Story] = []
    empty: list[StoryNote] = []

    for span in spans:
        lines = story_lines(story_words(span, timeline))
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
                "starts_at": round(span.starts_at, 2),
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


def real_meeting_folder(folder: Path, recordings: Path) -> Path:
    """The folder, only if it is a meeting folder directly inside recordings, and no link."""
    path = Path(os.path.abspath(folder))
    inside = path.parent.resolve() == recordings.resolve()

    if not inside or path.is_symlink() or not (path / MANIFEST).is_file():
        raise FramesError(f"{folder} is not a meeting folder directly inside {recordings.name}/.")

    return path


def take_frame(folder: Path, recordings: Path, number: int, at: float) -> Path | None:
    """Save the screen at a time inside a story, or None if none was shared then.

    A time outside the story is refused, so its frames show nothing from
    before its start or after its stop.
    """
    path = real_meeting_folder(folder, recordings)

    story = next((s for s in read_stories(path) if s["number"] == number), None)
    if story is None:
        raise FramesError(f"The meeting has no user story {number}.")

    if not story["starts_at"] <= at <= story["ends_at"]:
        raise FramesError(
            f"{at} is outside story {number}, which runs from "
            f"{story['starts_at']} to {story['ends_at']} seconds."
        )

    frames = path / FRAMES_FOLDER
    if frames.is_symlink():
        raise FramesError(f"{FRAMES_FOLDER}/ is a link, so nothing was saved.")

    endings = [old.stem.partition("-")[2] for old in frames.glob(f"{number}-*.png")]
    last = max((int(ending) for ending in endings if ending.isdecimal()), default=0)
    out = frames / f"{number}-{last + 1}.png"

    return extract_frame(load_meeting(path), at, out)


def check_frames(path: Path, lines: Sequence[str]) -> None:
    """Check each frame a story shows is its own, exists, and is described below it."""
    name = f"{STORIES_FOLDER}/{path.name}"
    written = [line.strip() for line in lines if line.strip()]

    for i, line in enumerate(written):
        if "![" not in line and FRAMES_FOLDER not in line:
            continue

        link = FRAME_LINK.fullmatch(line)
        if link is None:
            raise CheckError(
                f"{name}: show a frame on a line of its own, as "
                f"![What it shows](../{FRAMES_FOLDER}/1-1.png), and show no other picture."
            )

        shows, story, _ = link.groups()
        frame = f"{link.group(2)}-{link.group(3)}.png"
        if story != path.stem:
            raise CheckError(f"{name}: {frame} belongs to story {story}.")

        if not (path.parent.parent / FRAMES_FOLDER / frame).is_file():
            raise CheckError(f"{name}: {FRAMES_FOLDER}/{frame} does not exist.")

        below = written[i + 1] if i + 1 < len(written) else ""
        described = below.startswith(ON_SCREEN) and below.removeprefix(ON_SCREEN).strip()
        if not shows.strip() or not described:
            raise CheckError(
                f"{name}: {frame} needs text in its brackets, then a line below it "
                f'starting "{ON_SCREEN}" that says what it shows.'
            )


def check_story(path: Path) -> None:
    """Check a story's title, its headings in order with text under each, and its frames."""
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

    check_frames(path, lines)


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
