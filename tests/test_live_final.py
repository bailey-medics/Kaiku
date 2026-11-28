"""Tests for kaiku.live.final, which matches the final pass to the live one."""

import json
from pathlib import Path
from typing import Any

from kaiku.detect.trigger import Trigger
from kaiku.live.final import live_triggers, match_live, published_parts, restore_published


def live(number: int, speaker: str, at: float) -> dict[str, Any]:
    return {"number": number, "speaker": speaker, "at": at, "heard": "Kaiku"}


def test_a_trigger_found_again_within_five_seconds_keeps_its_live_number() -> None:
    numbered = match_live([Trigger("Ana", 14.5, "Kaiku")], [live(1, "Ana", 10.0)])

    (item,) = numbered
    assert (item.number, item.trigger.at, item.live, item.found) == (1, 14.5, True, True)


def test_a_trigger_more_than_five_seconds_away_is_not_the_same_request() -> None:
    numbered = match_live([Trigger("Ana", 15.5, "Kaiku")], [live(1, "Ana", 10.0)])

    assert [(i.number, i.trigger.at, i.found) for i in numbered] == [
        (1, 10.0, False),
        (2, 15.5, True),
    ]


def test_another_speaker_at_the_same_time_is_not_a_match() -> None:
    numbered = match_live([Trigger("Bo", 10.0, "Kaiku")], [live(1, "Ana", 10.0)])

    assert sorted((i.number, i.trigger.speaker) for i in numbered) == [(1, "Ana"), (2, "Bo")]


def test_a_trigger_the_call_missed_is_numbered_after_the_live_ones() -> None:
    found = [
        Trigger("Ana", 5.0, "Kaiku"),
        Trigger("Ana", 30.0, "Kaiku"),
        Trigger("Bo", 60.0, "Kaiku"),
    ]
    numbered = match_live(found, [live(1, "Ana", 30.5), live(2, "Bo", 61.0)])

    assert [(i.number, i.trigger.at, i.live) for i in numbered] == [
        (3, 5.0, False),
        (1, 30.0, True),
        (2, 60.0, True),
    ]


def test_a_live_trigger_the_final_pass_does_not_find_is_kept() -> None:
    numbered = match_live([], [live(1, "Ana", 10.0)])

    (item,) = numbered
    assert (item.number, item.trigger.speaker, item.found) == (1, "Ana", False)


def test_with_no_live_pass_the_triggers_are_numbered_from_one() -> None:
    found = [Trigger("Ana", 5.0, "Kaiku"), Trigger("Bo", 9.0, "Kaiku")]

    assert [i.number for i in match_live(found, [])] == [1, 2]


def test_a_meeting_that_was_not_live_has_no_live_triggers(tmp_path: Path) -> None:
    assert live_triggers(tmp_path) == []


def write_request(folder: Path, number: int, data: dict[str, Any]) -> Path:
    path = folder / "requests" / f"{number}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    return path


def test_an_issue_number_claude_dropped_is_put_back(tmp_path: Path) -> None:
    published = {"title": "Old", "issue": 42, "issue_url": "u", "published_hash": "h"}
    write_request(tmp_path, 1, published)
    write_request(tmp_path, 2, {"title": "Not published"})
    kept = published_parts(tmp_path, [1, 2, 3])

    path = write_request(tmp_path, 1, {"title": "Rewritten"})
    restore_published(tmp_path, kept)

    assert list(kept) == [1]
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "title": "Rewritten",
        "issue": 42,
        "issue_url": "u",
        "published_hash": "h",
    }
