"""Tests for kaiku.stories."""

import json
from pathlib import Path
from typing import Any

from kaiku.detect.trigger import KINDS, StoryNote, find_triggers, story_spans
from kaiku.stories import STORIES_FILE, tell_stories, write_stories
from kaiku.transcribe.timeline import TimedWord


def words(speaker: str, text: str, start: float = 0.0) -> list[TimedWord]:
    return [
        TimedWord(speaker=speaker, text=word, at=start + i, end=start + i + 0.5)
        for i, word in enumerate(text.split())
    ]


def write(folder: Path, timeline: list[TimedWord], starters: tuple[str, ...] = ("Ana",)) -> Any:
    """Write the timeline's stories, and read the file back, or None with no file."""
    timeline = sorted(timeline, key=lambda word: word.at)
    spans, notes = story_spans(find_triggers(timeline, KINDS["dev"]), timeline, starters)
    stories, empty = tell_stories(spans, timeline)
    path = write_stories(folder, stories, [*notes, *empty])

    return json.loads(path.read_text(encoding="utf-8")) if path is not None else None


def test_a_story_holds_what_everybody_said_inside_it(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Cy", "I use paper", 10.0)
    timeline += words("Ana", "why", 15.0) + words("Ana", "Kaiku stop user story build", 20.0)

    assert write(tmp_path, timeline) == {
        "stories": [
            {
                "number": 1,
                "started_by": "Ana",
                "at": 0.0,
                "ends_at": 20.0,
                "ended": "stopped",
                "lines": [
                    {"speaker": "Cy", "at": 10.0, "text": "I use paper"},
                    {"speaker": "Ana", "at": 15.0, "text": "why"},
                ],
            }
        ],
        "ignored": [],
    }


def test_one_long_line_is_cut_at_the_start_and_at_the_stop(tmp_path: Path) -> None:
    said = "secret before Kaiku start user story build inside Kaiku stop user story secret after"

    written = write(tmp_path, words("Ana", said))

    assert [line["text"] for line in written["stories"][0]["lines"]] == ["inside"]


def test_nothing_anybody_else_said_outside_the_phrases_is_kept(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build", 10.0)
    timeline += words("Ana", "Kaiku stop user story build", 30.0)
    timeline += words("Cy", "before", 5.0) + words("Cy", "during", 12.2)
    timeline += words("Cy", "inside", 20.0) + words("Cy", "stopping", 31.2)
    timeline += words("Cy", "after", 40.0)

    written = write(tmp_path, timeline)

    assert [line["text"] for line in written["stories"][0]["lines"]] == ["inside"]


def test_a_story_with_no_stop_keeps_the_last_word(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build")
    timeline.append(TimedWord("Cy", "bye", at=9.0, end=9.0))

    story = write(tmp_path, timeline)["stories"][0]

    assert story["ended"] == "session ended"
    assert [line["text"] for line in story["lines"]] == ["bye"]


def test_an_issue_inside_a_story_stays_in_its_lines(tmp_path: Path) -> None:
    said = "Kaiku start user story build Kaiku issue make it blue Kaiku stop user story"

    written = write(tmp_path, words("Ana", said))

    assert written["stories"][0]["lines"][0]["text"] == "Kaiku issue make it blue"


def test_what_was_ignored_is_written_beside_the_stories(tmp_path: Path) -> None:
    timeline = words("Cy", "Kaiku start user story build")
    timeline += words("Ana", "Kaiku start user story build hello", 10.0)

    written = write(tmp_path, timeline)

    assert written["ignored"] == [
        {
            "speaker": "Cy",
            "at": 0.0,
            "kind": "story-start",
            "reason": "not allowed to start a story",
        }
    ]


def test_a_story_in_which_nothing_was_said_is_noted_and_not_told() -> None:
    timeline = words("Ana", "Kaiku start user story build Kaiku stop user story")
    spans, _ = story_spans(find_triggers(timeline, KINDS["dev"]), timeline, ("Ana",))

    assert tell_stories(spans, timeline) == (
        [],
        [StoryNote("Ana", 0.0, "story-start", "nothing was said")],
    )


def test_with_no_stories_there_is_no_file_not_even_an_old_one(tmp_path: Path) -> None:
    (tmp_path / STORIES_FILE).write_text("old", encoding="utf-8")

    assert write(tmp_path, words("Ana", "hello there")) is None
    assert not (tmp_path / STORIES_FILE).exists()


def test_with_nobody_allowed_to_start_one_there_are_no_stories(tmp_path: Path) -> None:
    said = words("Ana", "Kaiku start user story build hello")

    assert write(tmp_path, said, starters=()) is None
