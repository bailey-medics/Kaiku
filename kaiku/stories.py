"""User stories: what was said between a story's start and its stop.

stories.json holds each story's own words, for Claude to write up. They are
cut word by word, not line by line, because one line can be a long speech
that runs past the start or the stop. Stories are private: they stay in the
meeting folder and are never published.

A story can show what a speaker had on screen. Its frames are kept in
story-frames/, apart from the story, so they can be deleted before it is.

A story keeps its number for good, through the call, the final pass and any
later run, because its build is recorded under it. story-numbers.json
remembers every number given and the story it belongs to.

live/story-marks.json remembers when each start and stop was heard during
the call. With the numbers, it keeps a request from running on into a
private story whose start a later pass mishears.
"""

import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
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
NUMBERS_FILE = "story-numbers.json"
MARKS_FILE = "story-marks.json"
FRAMES_FOLDER = "story-frames"

# A start by the same speaker within this of a known story's is that story.
MATCH_SECONDS = 5.0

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


def story_entry(story: Story) -> dict[str, Any]:
    """The story as stories.json and live/stories.json hold it."""
    span = story.span

    return {
        "number": span.number,
        "started_by": span.started_by,
        "repository": span.repository,
        "at": round(span.at, 2),
        "starts_at": round(span.starts_at, 2),
        "ends_at": round(span.ends_at, 2),
        "ended": span.ended,
        "lines": [
            {"speaker": line.speaker, "at": round(line.at, 2), "text": line.text}
            for line in story.lines
        ],
    }


def _entries(path: Path) -> list[dict[str, Any]]:
    """The stories in a stories file, or none when there is no file."""
    if not path.is_file():
        return []

    stories: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["stories"]

    return stories


def live_stories_path(folder: Path) -> Path:
    return folder / "live" / STORIES_FILE


def number_stories(folder: Path, stories: Sequence[Story]) -> list[Story]:
    """Give each story its number for good, and remember any new ones.

    A story is known by who started it and when, never by its place in the
    list. A number is never given to a second story, even when the first is
    not heard again.
    """
    path = folder / NUMBERS_FILE
    known: list[dict[str, Any]] = []
    if path.is_file():
        known = json.loads(path.read_text(encoding="utf-8"))

    unmatched = list(known)
    remembered = len(known)
    numbered: list[Story] = []

    for story in stories:
        span = story.span
        near = [
            entry
            for entry in unmatched
            if entry["started_by"] == span.started_by
            and abs(entry["at"] - span.at) <= MATCH_SECONDS
        ]

        if near:
            entry = min(near, key=lambda entry: abs(entry["at"] - span.at))
            unmatched.remove(entry)
        else:
            number = max((int(entry["number"]) for entry in known), default=0) + 1
            entry = {"number": number, "started_by": span.started_by, "at": round(span.at, 2)}
            known.append(entry)

        numbered.append(replace(story, span=replace(span, number=int(entry["number"]))))

    if len(known) > remembered:
        new = path.with_suffix(".new")
        new.write_text(json.dumps(known, indent=1), encoding="utf-8")
        new.replace(path)

    return numbered


def _marks(folder: Path) -> list[float]:
    path = folder / "live" / MARKS_FILE
    if not path.is_file():
        return []

    return [float(at) for at in json.loads(path.read_text(encoding="utf-8"))]


def remember_marks(folder: Path, times: Sequence[float]) -> None:
    """Remember when each story start and stop was heard live. None is ever forgotten."""
    known = set(_marks(folder))
    marks = known | {round(at, 2) for at in times}
    if marks == known:
        return

    path = folder / "live" / MARKS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(sorted(marks)), encoding="utf-8")
    new.replace(path)


def story_cuts(folder: Path) -> list[float]:
    """When any pass or run heard a story begin, or a mark live, found again or not.

    story-numbers.json is used rather than stories.json, because it also
    remembers a story that a later run replaced with another.
    """
    path = folder / NUMBERS_FILE
    known: list[dict[str, Any]] = []
    if path.is_file():
        known = json.loads(path.read_text(encoding="utf-8"))

    return sorted({*_marks(folder), *(float(entry["at"]) for entry in known)})


def kept_stories(folder: Path, found: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The stories known before and not found this time, which are kept as they were.

    One that overlaps a story that was found is now part of it, so it is
    left out, and its write-up is moved to live/ rather than deleted.
    """
    before = {int(entry["number"]): entry for entry in _entries(live_stories_path(folder))}
    before.update({int(entry["number"]): entry for entry in _entries(folder / STORIES_FILE)})
    numbers = {int(entry["number"]) for entry in found}
    kept: list[dict[str, Any]] = []

    for number, entry in sorted(before.items()):
        if number in numbers:
            continue

        overlaps = any(
            entry["starts_at"] < other["ends_at"] and other["starts_at"] < entry["ends_at"]
            for other in found
        )
        if not overlaps:
            kept.append(entry)
            continue

        written = story_path(folder, number)
        if written.is_file():
            retired = folder / "live" / f"story-{number}.md"
            retired.parent.mkdir(exist_ok=True)
            written.replace(retired)

    return kept


def write_stories(
    folder: Path, stories: Sequence[Story], notes: Sequence[StoryNote]
) -> Path | None:
    """Write stories.json, with any story known before. With none there is no file."""
    path = folder / STORIES_FILE
    found = [story_entry(story) for story in stories]
    entries = sorted([*found, *kept_stories(folder, found)], key=lambda entry: entry["at"])

    if not entries:
        path.unlink(missing_ok=True)
        return None

    ignored = [{**asdict(note), "at": round(note.at, 2)} for note in notes]
    content = json.dumps({"stories": entries, "ignored": ignored}, indent=1)
    path.write_text(content, encoding="utf-8")

    return path


def write_live_story(folder: Path, story: Story) -> dict[str, Any]:
    """Add a story that stopped during the call to live/stories.json, and return its entry."""
    path = live_stories_path(folder)
    entry = story_entry(story)
    content = {"stories": [*_entries(path), entry], "ignored": []}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=1), encoding="utf-8")

    return entry


def story_path(folder: Path, number: int) -> Path:
    return folder / STORIES_FOLDER / f"{number}.md"


def read_stories(folder: Path) -> list[dict[str, Any]]:
    """The meeting's stories, from the call's own file until there is a final one."""
    path = folder / STORIES_FILE
    if not path.is_file():
        path = live_stories_path(folder)
    if not path.is_file():
        raise CheckError(f"{folder} has no {STORIES_FILE}, so it has no user stories.")

    return _entries(path)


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


def check_live_story(folder: Path, number: int) -> Path:
    """Check the one story Claude wrote during the meeting, against live/stories.json."""
    if not any(entry["number"] == number for entry in _entries(live_stories_path(folder))):
        raise CheckError(f"live/{STORIES_FILE} has no user story {number}.")

    path = story_path(folder, number)
    check_story(path)

    return path
