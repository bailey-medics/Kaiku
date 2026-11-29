"""Tests for kaiku.detect.trigger."""

import pytest

from kaiku.detect.trigger import (
    KINDS,
    Kind,
    StoryNote,
    StorySpan,
    edit_distance,
    find_triggers,
    story_spans,
)
from kaiku.settings import Purpose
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


def test_a_dev_meeting_hears_only_issues() -> None:
    timeline = words("Ana", "Kaiku issue blue Kaiku action call Bo Kaiku done")

    triggers = find_triggers(timeline, KINDS["dev"])

    assert [(t.at, t.kind) for t in triggers] == [(0.0, "issue")]


def test_a_business_meeting_hears_issues_actions_and_done() -> None:
    timeline = words("Ana", "Kaiku issue blue Kaiku action call Bo Kaiku done the contract")

    triggers = find_triggers(timeline, KINDS["business"])

    assert [(t.at, t.kind) for t in triggers] == [(0.0, "issue"), (3.0, "action"), (7.0, "done")]


@pytest.mark.parametrize(("said", "kind"), [("actions", "action"), ("done,", "done")])
def test_the_kind_word_is_matched_loosely_on_case_and_plurals(said: str, kind: str) -> None:
    triggers = find_triggers(words("Ana", f"Kaiko {said.upper()} now"), KINDS["business"])

    assert [t.kind for t in triggers] == [kind]


def test_two_words_run_together_work_for_every_kind() -> None:
    triggers = find_triggers(words("Ana", "Kai koo action call Bo"), KINDS["business"])

    assert [(t.heard, t.kind) for t in triggers] == [("Kai koo", "action")]


def test_without_kinds_only_issues_are_heard_as_before() -> None:
    assert [t.kind for t in find_triggers(words("Ana", "Kaiku action Kaiku issue"))] == ["issue"]


STORIES: tuple[Kind, ...] = ("issue", "story-start", "story-stop")


def spans_in(
    timeline: list[TimedWord], starters: tuple[str, ...] = ("Ana",)
) -> tuple[list[StorySpan], list[StoryNote]]:
    timeline = sorted(timeline, key=lambda w: w.at)

    return story_spans(find_triggers(timeline, STORIES), timeline, starters)


@pytest.mark.parametrize(
    "phrase",
    [
        "start user story build",
        "Start, user story. Build",
        "start build user story",
        "start user stories builds",
        "start userstory build",
        "start user-story build",
        "start building userstories",
        "start a user story build",
        "start building the user story",
        "start the build this user story",
        "start this user story the build",
    ],
)
def test_each_way_of_starting_a_story_is_heard(phrase: str) -> None:
    triggers = find_triggers(words("Ana", f"so Kaiku {phrase} we begin"), STORIES)

    assert [(t.at, t.kind) for t in triggers] == [(1.0, "story-start")]
    assert triggers[0].phrase_end == 1.0 + len(phrase.split()) + 0.5


@pytest.mark.parametrize(
    "phrase",
    [
        "stop user story build",
        "end user story build",
        "stop build user story",
        "stop user story",
        "end the user stories",
        "stop this userstory",
        "stop building the user story",
    ],
)
def test_each_way_of_stopping_a_story_is_heard(phrase: str) -> None:
    triggers = find_triggers(words("Ana", f"so Kaiku {phrase} thank you"), STORIES)

    assert [(t.at, t.kind) for t in triggers] == [(1.0, "story-stop")]
    assert triggers[0].phrase_end == 1.0 + len(phrase.split()) + 0.5


@pytest.mark.parametrize(
    "said",
    [
        "Kaiku start user story",
        "Kaiku start user story and then build",
        "Kaiku start build",
        "Kaiku start user build",
        "Kaiku please start user story build",
        "Kaiku build user story",
        "Kaiku stop build",
        "Kaiku stop",
        "Kaiku",
        "start user story build",
        "stop user story build",
    ],
)
def test_other_words_neither_start_nor_stop_a_story(said: str) -> None:
    assert find_triggers(words("Ana", said), STORIES) == []


@pytest.mark.parametrize("name", ["Kaiko", "Kyku", "Kai koo"])
def test_a_misheard_name_starts_a_story_once(name: str) -> None:
    triggers = find_triggers(words("Ana", f"{name} start user story build"), STORIES)

    assert [(t.heard, t.kind) for t in triggers] == [(name, "story-start")]


def test_another_speaker_does_not_complete_a_story_phrase() -> None:
    timeline = words("Ana", "Kaiku start user") + words("Bo", "story build", 3.0)

    assert find_triggers(timeline, STORIES) == []


def test_another_speaker_talking_over_a_phrase_does_not_break_it() -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Bo", "yes go on", 1.2)

    triggers = find_triggers(sorted(timeline, key=lambda w: w.at), STORIES)

    assert [(t.speaker, t.kind) for t in triggers] == [("Ana", "story-start")]


@pytest.mark.parametrize("purpose", ["dev", "business"])
def test_every_meeting_hears_stories(purpose: Purpose) -> None:
    said = words("Ana", "Kaiku start user story build Kaiku stop user story build")

    assert [t.kind for t in find_triggers(said, KINDS[purpose])] == ["story-start", "story-stop"]


def test_a_story_runs_from_after_its_start_to_its_stop() -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Cy", "I use paper", 10.0)
    timeline += words("Ana", "Kaiku stop user story build bye", 20.0)

    spans, notes = spans_in(timeline)

    assert spans == [StorySpan(1, "Ana", 0.0, 4.5, 20.0, "stopped")]
    assert notes == []


def test_one_meeting_can_hold_two_stories() -> None:
    timeline = words("Ana", "Kaiku start user story build one Kaiku stop user story")
    timeline += words("Ana", "Kaiku start user story build two Kaiku end user story", 30.0)

    spans, notes = spans_in(timeline)

    assert [(s.number, s.at, s.ends_at) for s in spans] == [(1, 0.0, 6.0), (2, 30.0, 36.0)]
    assert notes == []


def test_a_story_with_no_stop_runs_to_the_last_word_of_the_meeting() -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Cy", "the end", 40.0)

    spans, _ = spans_in(timeline)

    assert [(s.ends_at, s.ended) for s in spans] == [(41.5, "session ended")]


def test_a_second_start_is_ignored_and_noted() -> None:
    timeline = words("Ana", "Kaiku start user story build")
    timeline += words("Ana", "Kaiku start user story build", 10.0)
    timeline += words("Ana", "Kaiku stop user story build", 20.0)

    spans, notes = spans_in(timeline)

    assert [(s.at, s.ends_at) for s in spans] == [(0.0, 20.0)]
    assert notes == [StoryNote("Ana", 10.0, "story-start", "a story was already open")]


def test_a_stop_with_nothing_open_is_ignored_and_noted() -> None:
    spans, notes = spans_in(words("Ana", "Kaiku stop user story build"))

    assert spans == []
    assert notes == [StoryNote("Ana", 0.0, "story-stop", "no story was open")]


def test_a_start_from_somebody_not_allowed_is_ignored_and_noted() -> None:
    spans, notes = spans_in(words("Cy", "Kaiku start user story build hello"))

    assert spans == []
    assert notes == [StoryNote("Cy", 0.0, "story-start", "not allowed to start a story")]


def test_nobody_can_start_a_story_when_nobody_is_allowed() -> None:
    spans, notes = spans_in(words("Ana", "Kaiku start user story build hello"), starters=())

    assert spans == []
    assert [note.reason for note in notes] == ["not allowed to start a story"]


def test_anyone_can_stop_a_story() -> None:
    timeline = words("Ana", "Kaiku start user story build")
    timeline += words("Cy", "Kaiku stop user story", 10.0)

    spans, notes = spans_in(timeline)

    assert [(s.started_by, s.ends_at, s.ended) for s in spans] == [("Ana", 10.0, "stopped")]
    assert notes == []


def test_an_issue_inside_a_story_leaves_the_story_open() -> None:
    timeline = words("Ana", "Kaiku start user story build Kaiku issue make it blue")
    timeline += words("Ana", "Kaiku stop user story", 20.0)

    spans, _ = spans_in(timeline)

    assert [(s.at, s.ends_at) for s in spans] == [(0.0, 20.0)]
    assert [t.kind for t in find_triggers(timeline, STORIES)] == [
        "story-start",
        "issue",
        "story-stop",
    ]


NAMES = {
    ("turva",): "turva",
    ("turver",): "turva",
    ("other",): "other",
    ("other", "app"): "other-app",
}


def start_of(said: str) -> tuple[str | None, float | None]:
    """The repository of the one start in what Ana says, and when its phrase ends."""
    (trigger,) = find_triggers(words("Ana", said), STORIES, NAMES)

    return trigger.repository, trigger.phrase_end


@pytest.mark.parametrize(
    ("said", "repository", "end"),
    [
        ("Kaiku start user story build", "turva", 4.5),
        ("Kaiku start user story build we use paper", "turva", 4.5),
        ("Kaiku start user story build Turva is good", "turva", 4.5),
        ("Kaiku start user story build in Turva", "turva", 6.5),
        ("Kaiku, start user story build. In Turva. We use paper", "turva", 6.5),
        ("Kaiku start building the user story in turver now", "turva", 6.5 + 1),
        ("Kaiku start user story build in other things", "other", 6.5),
        ("Kaiku start user story build in other app", "other-app", 7.5),
        ("Kai koo start user story build in other app", "other-app", 8.5),
        ("Kaiku start the build the user story in other app", "other-app", 9.5),
        ("Kaiku start user story build in Turva's app", None, 4.5),
        ("Kaiku start user story build in Turvas", None, 4.5),
        ("Kaiku start user story build in the clinic", None, 4.5),
        ("Kaiku start user story build in", None, 4.5),
    ],
)
def test_a_start_may_name_its_repository(said: str, repository: str | None, end: float) -> None:
    assert start_of(said) == (repository, end)


def test_only_turva_is_known_unless_more_are_given() -> None:
    (trigger,) = find_triggers(words("Ana", "Kaiku start user story build in other"), STORIES)

    assert trigger.repository is None


def test_a_stop_names_no_repository() -> None:
    said = words("Ana", "Kaiku stop user story build in the end")

    assert find_triggers(said, STORIES)[0].phrase_end == 4.5


def test_a_repository_said_by_somebody_else_does_not_count() -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Bo", "in other", 5.0)
    timeline += words("Ana", "in other", 30.0)

    (trigger,) = find_triggers(sorted(timeline, key=lambda w: w.at), STORIES, NAMES)

    assert (trigger.repository, trigger.phrase_end) == ("turva", 4.5)


def test_a_repository_must_be_said_straight_after_the_start() -> None:
    start = words("Ana", "Kaiku start user story build")

    (later,) = find_triggers(start + words("Ana", "in other", 6.6), STORIES, NAMES)
    (in_time,) = find_triggers(start + words("Ana", "in other", 6.5), STORIES, NAMES)
    broken = start + words("Ana", "in", 5.0) + words("Ana", "other", 9.0)
    (split,) = find_triggers(broken, STORIES, NAMES)

    assert (later.repository, in_time.repository, split.repository) == ("turva", "other", None)


def test_a_repeated_start_never_changes_an_open_storys_repository() -> None:
    timeline = words("Ana", "Kaiku start user story build in other app hello")
    timeline += words("Ana", "Kaiku start user story build in Turva", 20.0)
    timeline += words("Ana", "Kaiku stop user story", 40.0)

    spans, notes = story_spans(find_triggers(timeline, STORIES, NAMES), timeline, ("Ana",))

    assert [(span.repository, span.starts_at) for span in spans] == [("other-app", 7.5)]
    assert [note.reason for note in notes] == ["a story was already open"]
