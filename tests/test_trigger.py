"""Tests for kaiku.detect.trigger."""

import pytest

from kaiku.detect.trigger import edit_distance, find_triggers
from kaiku.transcribe.timeline import TimedWord


def words(speaker: str, text: str, start: float = 0.0) -> list[TimedWord]:
    return [
        TimedWord(speaker=speaker, text=word, at=start + i, end=start + i + 0.5)
        for i, word in enumerate(text.split())
    ]


@pytest.mark.parametrize("heard", ["Kaiku", "Kaiku,", "Kaiko", "Kyku", "Kiku", "KAIKU"])
def test_the_name_and_its_near_misses_are_found(heard: str) -> None:
    triggers = find_triggers(words("Ana", f"right {heard} issue, make it blue"))

    assert [(t.speaker, t.at, t.heard) for t in triggers] == [("Ana", 1.0, heard)]


def test_a_name_heard_as_two_words_is_found() -> None:
    triggers = find_triggers(words("Ana", "so Kai koo issue please"))

    assert [(t.at, t.heard) for t in triggers] == [(1.0, "Kai koo")]


def test_a_word_before_the_name_does_not_count_it_twice() -> None:
    triggers = find_triggers(words("Ana", "the button on, Kaiku issue, can you"))

    assert [t.heard for t in triggers] == ["Kaiku"]


def test_the_name_without_issue_is_not_a_trigger() -> None:
    assert find_triggers(words("Ana", "hi Kaiku, I just want to try this")) == []


def test_issue_without_the_name_is_not_a_trigger() -> None:
    assert find_triggers(words("Ana", "there is an issue with this button")) == []


def test_issue_from_another_speaker_does_not_complete_the_phrase() -> None:
    timeline = words("Ana", "Kaiku", 0.0) + words("Bo", "issue", 0.5) + words("Ana", "hm", 2.0)
    timeline.sort(key=lambda w: w.at)

    assert find_triggers(timeline) == []


def test_triggers_from_two_speakers_come_back_in_time_order() -> None:
    timeline = words("Bo", "Kaiku issue one", 10.0) + words("Ana", "Kaiku issue two", 2.0)

    triggers = find_triggers(sorted(timeline, key=lambda w: w.at))

    assert [(t.speaker, t.at) for t in triggers] == [("Ana", 2.0), ("Bo", 10.0)]


def test_short_words_are_not_taken_for_the_name() -> None:
    assert find_triggers(words("Ana", "ku issue")) == []


def test_edit_distance() -> None:
    assert edit_distance("kaiku", "kaiku") == 0
    assert edit_distance("kaiku", "kiku") == 1
    assert edit_distance("kaiku", "kyku") == 2
    assert edit_distance("kaiku", "button") > 2
