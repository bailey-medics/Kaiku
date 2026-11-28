"""Tests for kaiku.detect.requests, which writes triggers.json."""

import json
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


def test_each_window_stops_at_the_next_trigger(tmp_path: Path) -> None:
    triggers = [Trigger("Ana", 1.0, "Kaiku"), Trigger("Ana", 6.0, "Kaiku")]
    frames = [tmp_path / "frames" / "1.png", tmp_path / "frames" / "2.png"]

    path = write_triggers(tmp_path, triggers, TIMELINE, frames)

    first, second = json.loads(path.read_text(encoding="utf-8"))
    assert first["number"] == 1
    assert first["frame"] == "frames/1.png"
    assert [line["text"] for line in first["lines"]] == ["Kaiku issue, bigger", "agreed"]
    assert second["speaker"] == "Ana"
    assert [line["text"] for line in second["lines"]] == ["Kaiku issue, red"]
