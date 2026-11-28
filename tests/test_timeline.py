"""Tests for kaiku.transcribe.timeline."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from kaiku.meeting import Meeting, Participant, Screen
from kaiku.transcribe.timeline import build_timeline, offset_seconds
from kaiku.transcribe.whisper import Transcript, Word

START = datetime(2026, 12, 4, 14, 0, 0, tzinfo=UTC)


def meeting(ana_after: float, bo_after: float, screen_after: float) -> Meeting:
    folder = Path("/meeting")
    people = (
        Participant("Ana", folder / "ana.webm", START + timedelta(seconds=ana_after)),
        Participant("Bo", folder / "bo.webm", START + timedelta(seconds=bo_after)),
    )
    screen = Screen(folder / "screen.webm", START + timedelta(seconds=screen_after))

    return Meeting(folder=folder, date=date(2026, 12, 4), participants=people, screen=screen)


def test_two_speakers_three_seconds_apart_merge_in_order() -> None:
    the_meeting = meeting(ana_after=0.0, bo_after=3.0, screen_after=1.0)
    ana = Transcript("Ana", "tiny.en", (Word("one", 1.0, 1.2), Word("three", 5.0, 5.2)))
    bo = Transcript("Bo", "tiny.en", (Word("two", 1.0, 1.2),))

    timeline = build_timeline(the_meeting, [ana, bo])

    assert [(w.speaker, w.text, w.at) for w in timeline] == [
        ("Ana", "one", 1.0),
        ("Bo", "two", 4.0),
        ("Ana", "three", 5.0),
    ]


def test_meeting_time_starts_at_the_earliest_file_the_screen_included() -> None:
    the_meeting = meeting(ana_after=2.0, bo_after=4.0, screen_after=0.0)
    ana = Transcript("Ana", "tiny.en", (Word("hello", 0.5, 0.9),))

    timeline = build_timeline(the_meeting, [ana])

    assert timeline[0].at == 2.5
    assert the_meeting.screen is not None
    assert offset_seconds(the_meeting, the_meeting.screen.started_at) == 0.0


def test_a_meeting_with_no_screen_share_starts_at_the_earliest_person() -> None:
    with_screen = meeting(ana_after=2.0, bo_after=4.0, screen_after=0.0)
    the_meeting = Meeting(with_screen.folder, with_screen.date, with_screen.participants, None)
    ana = Transcript("Ana", "tiny.en", (Word("hello", 0.5, 0.9),))

    assert build_timeline(the_meeting, [ana])[0].at == 0.5
