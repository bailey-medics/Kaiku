"""Tests for kaiku.detect.requests, which writes triggers.json."""

import json
import struct
from pathlib import Path

from kaiku.detect.requests import as_lines, write_triggers
from kaiku.detect.trigger import Trigger
from kaiku.transcribe.timeline import TimedWord


def word(speaker: str, text: str, at: float) -> TimedWord:
    return TimedWord(speaker=speaker, text=text, at=at, end=at + 0.4)


TIMELINE = [
    word("Ana", "Kaiku", 1.0),
    word("Ana", "issue,", 1.5),
    word("Ana", "bigger", 2.0),
    word("Bo", "agreed", 3.0),
    word("Ana", "Kaiku", 6.0),
    word("Ana", "issue,", 6.5),
    word("Ana", "red", 7.0),
]


def test_words_become_one_line_per_turn() -> None:
    lines = as_lines(TIMELINE[:4])

    assert [(line.speaker, line.at, line.text) for line in lines] == [
        ("Ana", 1.0, "Kaiku issue, bigger"),
        ("Bo", 3.0, "agreed"),
    ]


def png(path: Path, width: int, height: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
    path.write_bytes(header + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00")

    return path


def test_each_window_stops_at_the_next_trigger(tmp_path: Path) -> None:
    triggers = [Trigger("Ana", 1.0, "Kaiku"), Trigger("Ana", 6.0, "Kaiku")]
    frames: list[Path | None] = [
        png(tmp_path / "frames" / "1.png", 1536, 752),
        png(tmp_path / "frames" / "2.png", 1536, 752),
    ]

    path = write_triggers(tmp_path, triggers, TIMELINE, frames)

    first, second = json.loads(path.read_text(encoding="utf-8"))
    assert first["number"] == 1
    assert first["frame"] == "frames/1.png"
    assert first["frame_size"] == [1536, 752]
    assert [line["text"] for line in first["lines"]] == ["Kaiku issue, bigger", "agreed"]
    assert second["speaker"] == "Ana"
    assert [line["text"] for line in second["lines"]] == ["Kaiku issue, red"]


def test_a_trigger_with_no_screen_share_has_a_null_frame(tmp_path: Path) -> None:
    triggers = [Trigger("Ana", 1.0, "Kaiku")]

    path = write_triggers(tmp_path, triggers, TIMELINE, [None])

    (entry,) = json.loads(path.read_text(encoding="utf-8"))
    assert entry["frame"] is None
    assert entry["frame_size"] is None


def test_given_numbers_are_kept_and_windows_still_stop_at_the_next_trigger(
    tmp_path: Path,
) -> None:
    triggers = [Trigger("Ana", 1.0, "Kaiku"), Trigger("Ana", 6.0, "Kaiku")]

    path = write_triggers(tmp_path, triggers, TIMELINE, [None, None], numbers=[3, 1])

    first, second = json.loads(path.read_text(encoding="utf-8"))
    assert (first["number"], second["number"]) == (3, 1)
    assert [line["text"] for line in first["lines"]] == ["Kaiku issue, bigger", "agreed"]


def test_a_window_also_stops_at_a_story_start_that_is_not_a_trigger(tmp_path: Path) -> None:
    triggers = [Trigger("Ana", 1.0, "Kaiku")]
    second_speaker = next(word.at for word in TIMELINE if word.text == "agreed")

    path = write_triggers(tmp_path, triggers, TIMELINE, [None], cuts=[0.5, second_speaker, 99.0])

    (entry,) = json.loads(path.read_text(encoding="utf-8"))
    assert [line["text"] for line in entry["lines"]] == ["Kaiku issue, bigger"]
