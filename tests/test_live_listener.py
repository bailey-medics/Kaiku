"""Tests for kaiku.live.listener, with made-up timelines and meetings."""

import json
import subprocess
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from kaiku.detect.trigger import STORY_KINDS, Trigger, find_triggers
from kaiku.live.listener import Listener, LiveTrigger, TriggerBook, is_ready
from kaiku.settings import DEFAULTS, Settings, load_settings
from kaiku.stories import story_cuts
from kaiku.transcribe.timeline import TimedWord
from kaiku.transcribe.whisper import WhisperSegment, WhisperWord


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def settings(tmp_path: Path, **values: int) -> Settings:
    env = tmp_path / ".env"
    env.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")

    return load_settings(env)


def word(speaker: str, text: str, at: float) -> TimedWord:
    return TimedWord(speaker=speaker, text=text, at=at, end=at + 0.4)


def test_triggers_are_numbered_in_the_order_found() -> None:
    book = TriggerBook()

    book.update([Trigger("Ana", 10.0, "Kaiku")])
    book.update([Trigger("Ana", 10.0, "Kaiku"), Trigger("Bo", 40.0, "Kaiku")])
    book.update([Trigger("Ana", 25.0, "Kaiku")])

    assert [(t.number, t.speaker, t.at) for t in book.triggers] == [
        (1, "Ana", 10.0),
        (2, "Bo", 40.0),
        (3, "Ana", 25.0),
    ]


def test_the_same_trigger_heard_again_slightly_moved_is_not_a_second_request() -> None:
    book = TriggerBook()
    book.update([Trigger("Ana", 10.0, "Kaiku")])

    added = book.update([Trigger("Ana", 11.5, "Kaiko")])

    assert added == []
    assert len(book.triggers) == 1


def test_another_speaker_at_the_same_time_is_a_second_request() -> None:
    book = TriggerBook()
    book.update([Trigger("Ana", 10.0, "Kaiku")])

    assert len(book.update([Trigger("Bo", 10.5, "Kaiku")])) == 1


TRIGGER = LiveTrigger(number=1, speaker="Ana", at=10.0, heard="Kaiku")
TALK = [word("Ana", "Kaiku", 10.0), word("Ana", "issue,", 10.5), word("Ana", "blue", 12.0)]


def test_a_request_waits_while_the_speaker_is_still_talking(tmp_path: Path) -> None:
    # Ana's last word ends at 12.4s, and her audio is heard to 20s: 7.6s quiet.
    assert not is_ready(TRIGGER, TALK, 20.0, settings(tmp_path))


def test_a_request_is_ready_once_the_speaker_has_been_quiet(tmp_path: Path) -> None:
    assert is_ready(TRIGGER, TALK, 27.5, settings(tmp_path))


def test_a_request_is_ready_after_the_wait_however_long_they_talk(tmp_path: Path) -> None:
    chatty = [word("Ana", "more", float(at)) for at in range(10, 101)]

    assert not is_ready(TRIGGER, chatty, 99.0, settings(tmp_path))
    assert is_ready(TRIGGER, chatty, 100.0, settings(tmp_path))


def test_others_talking_does_not_end_the_request(tmp_path: Path) -> None:
    # Bo replies and goes quiet, but Ana is still talking at 25s.
    talk = [*TALK, word("Bo", "agreed", 13.0), word("Ana", "and", 25.0)]

    assert not is_ready(TRIGGER, talk, 30.0, settings(tmp_path))


def test_a_second_trigger_while_the_first_waits_gets_its_own_number(tmp_path: Path) -> None:
    book = TriggerBook()
    book.update([Trigger("Ana", 10.0, "Kaiku")])
    book.update([Trigger("Ana", 10.0, "Kaiku"), Trigger("Ana", 14.0, "Kaiku")])
    first, second = book.triggers
    talk = [*TALK, word("Ana", "Kaiku", 14.0), word("Ana", "issue", 14.5)]

    assert (first.number, second.number) == (1, 2)
    assert not is_ready(first, talk, 25.0, settings(tmp_path))
    assert not is_ready(second, talk, 25.0, settings(tmp_path))


# A whole meeting, listened to with a stand-in for Whisper.


class HeardWord:
    def __init__(self, word: str, start: float, end: float) -> None:
        self.word = word
        self.start = start
        self.end = end


class HeardSegment:
    def __init__(self, words: list[WhisperWord]) -> None:
        self._words = words

    @property
    def words(self) -> Iterable[WhisperWord]:
        return self._words


class FirstCutHearsARequest:
    """Hears "Kaiku issue, make it blue" in the first cut, and nothing after."""

    def __init__(self) -> None:
        self.cuts = 0

    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        initial_prompt: str,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> tuple[Iterable[WhisperSegment], object]:
        self.cuts += 1
        if self.cuts > 1:
            return iter([]), None

        texts = ["Kaiku", "issue,", "make", "it", "blue"]
        words: list[WhisperWord] = [
            HeardWord(f" {t}", 0.5 + i * 0.3, 0.7 + i * 0.3) for i, t in enumerate(texts)
        ]

        return iter([HeardSegment(words)]), None


def record(path: Path, seconds: float) -> None:
    """Make a recording of a tone, over any there was, as if the call had gone on."""
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=duration={seconds}",
            "-c:a",
            "libopus",
            str(path),
        ],
        check=True,
    )


def meeting_folder(folder: Path, seconds: float) -> Path:
    record(folder / "ana.webm", seconds)
    manifest = {
        "date": "2026-12-04",
        "participants": [
            {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:00Z"}
        ],
    }
    (folder / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")

    return folder


def test_a_meeting_is_listened_to_and_its_request_handed_on_once(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, 8.0)
    the_settings = settings(
        tmp_path,
        KAIKU_LIVE_CHUNK_SECONDS=3,
        KAIKU_LIVE_OVERLAP_SECONDS=1,
        KAIKU_LIVE_QUIET_SECONDS=5,
    )
    ready: list[dict[str, object]] = []
    listener = Listener(
        folder,
        the_settings,
        on_ready=ready.append,
        make_model=lambda _: FirstCutHearsARequest(),
        say=lambda _: None,
    )

    listener.listen_once()  # 0s to 3s: the request is heard, Ana talks to 1.9s
    assert ready == []
    listener.listen_once()  # 3s to 6s: quiet for 4.1s, not yet 5
    assert ready == []
    while listener.listen_once(final=True):  # what is left: quiet long enough
        pass

    (entry,) = ready
    assert entry["number"] == 1
    assert entry["speaker"] == "Ana"
    assert entry["frame"] is None
    assert entry["lines"] == [{"speaker": "Ana", "at": 0.5, "text": "Kaiku issue, make it blue"}]
    saved = json.loads((folder / "live" / "triggers.json").read_text(encoding="utf-8"))
    assert saved == ready


def test_a_meeting_nobody_has_joined_yet_is_waited_for(tmp_path: Path) -> None:
    listener = Listener(tmp_path, settings(tmp_path), make_model=lambda _: FirstCutHearsARequest())

    assert listener.listen_once() == 0
    assert not (tmp_path / "live").exists()


def test_a_business_listener_hears_actions_too(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, 8.0)

    class HearsAnAction(FirstCutHearsARequest):
        def transcribe(
            self,
            audio: str,
            *,
            beam_size: int,
            initial_prompt: str,
            word_timestamps: bool,
            vad_filter: bool,
        ) -> tuple[Iterable[WhisperSegment], object]:
            self.cuts += 1
            if self.cuts > 1:
                return iter([]), None
            words: list[WhisperWord] = [
                HeardWord(" Kaiku", 0.5, 0.7),
                HeardWord(" action", 0.8, 1.0),
            ]
            return iter([HeardSegment(words)]), None

    ready: list[dict[str, object]] = []
    listener = Listener(
        folder,
        settings(tmp_path, KAIKU_LIVE_CHUNK_SECONDS=3, KAIKU_LIVE_OVERLAP_SECONDS=1),
        on_ready=ready.append,
        make_model=lambda _: HearsAnAction(),
        say=lambda _: None,
        kinds=("issue", "action", "done"),
    )

    while listener.listen_once(final=True):
        pass

    assert [entry["kind"] for entry in ready] == ["action"]


def said(speaker: str, text: str, start: float) -> list[TimedWord]:
    return [word(speaker, w, start + i) for i, w in enumerate(text.split())]


def story_listener(folder: Path, builders: str = "Ana") -> tuple[Listener, list[dict[str, Any]]]:
    env = folder / ".env"
    env.write_text(f"KAIKU_BUILDERS={builders}\n", encoding="utf-8")
    handed: list[dict[str, Any]] = []
    listener = Listener(folder, load_settings(env), on_story=handed.append, say=lambda _: None)

    return listener, handed


def hear(
    listener: Listener,
    timeline: list[TimedWord],
    heard: dict[str, float],
    *,
    drained: bool = False,
) -> None:
    """One pass over a timeline, with each speaker transcribed as far as the time given."""
    marks = find_triggers(timeline, STORY_KINDS)
    listener._hand_on_stories(marks, timeline, heard, drained=drained)


START = said("Ana", "Kaiku start user story build", 10.0)
STOP = said("Ana", "Kaiku stop user story build", 40.0)


def test_a_story_is_handed_on_once_after_its_stop(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path)
    talk = said("Cy", "I use paper", 20.0)

    hear(listener, [*START, *talk], {"Ana": 30.0, "Cy": 30.0})
    assert handed == []
    hear(listener, [*START, *talk, *STOP], {"Ana": 60.0, "Cy": 60.0})
    hear(listener, [*START, *talk, *STOP], {"Ana": 90.0, "Cy": 90.0})

    (entry,) = handed
    assert (entry["number"], entry["kind"], entry["ends_at"]) == (1, "story", 40.0)
    assert [line["text"] for line in entry["lines"]] == ["I use paper"]
    saved = json.loads((tmp_path / "live" / "stories.json").read_text(encoding="utf-8"))
    assert [story["number"] for story in saved["stories"]] == [1]


def test_a_story_waits_until_everybody_is_transcribed_to_its_stop(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path)
    timeline = [*START, *said("Cy", "early", 20.0), *STOP]

    hear(listener, timeline, {"Ana": 60.0, "Cy": 30.0})
    assert handed == []

    late = sorted([*timeline, *said("Cy", "late", 35.0)], key=lambda w: w.at)
    hear(listener, late, {"Ana": 60.0, "Cy": 60.0})
    assert [line["text"] for line in handed[0]["lines"]] == ["early late"]


def test_somebody_who_has_left_does_not_hold_up_a_story_for_good(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path)
    timeline = [*START, *said("Cy", "bye", 20.0), *STOP]

    hear(listener, timeline, {"Ana": 129.0, "Cy": 25.0})
    assert handed == []
    hear(listener, timeline, {"Ana": 130.0, "Cy": 25.0})
    assert len(handed) == 1


def test_a_story_still_open_when_the_call_ends_is_left_to_the_final_pass(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path)

    hear(listener, [*START, *said("Cy", "hello", 20.0)], {"Ana": 60.0}, drained=True)

    assert handed == []
    assert not (tmp_path / "live").exists()


def test_a_live_story_needs_somebody_allowed_to_start_it(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path, builders="Bo")

    hear(listener, [*START, *said("Cy", "hi", 20.0), *STOP], {"Ana": 60.0}, drained=True)

    assert handed == []


def test_a_story_whose_start_moves_a_little_is_not_handed_on_twice(tmp_path: Path) -> None:
    listener, handed = story_listener(tmp_path)
    talk = said("Cy", "hi", 20.0)
    moved = said("Ana", "Kaiku start user story build", 12.0)

    hear(listener, [*START, *talk, *STOP], {"Ana": 60.0})
    hear(listener, [*moved, *talk, *STOP], {"Ana": 60.0})

    assert len(handed) == 1


def test_a_live_request_ends_where_a_private_story_starts(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, 12.0)

    class HearsAnIssueThenAStory(FirstCutHearsARequest):
        def transcribe(
            self,
            audio: str,
            *,
            beam_size: int,
            initial_prompt: str,
            word_timestamps: bool,
            vad_filter: bool,
        ) -> tuple[Iterable[WhisperSegment], object]:
            self.cuts += 1
            if self.cuts > 1:
                return iter([]), None
            texts = [
                "Kaiku",
                "issue",
                "blue",
                "Kaiku",
                "start",
                "user",
                "story",
                "build",
                "private",
            ]
            heard: list[WhisperWord] = [
                HeardWord(f" {t}", 0.2 + i * 0.3, 0.4 + i * 0.3) for i, t in enumerate(texts)
            ]
            return iter([HeardSegment(heard)]), None

    ready: list[dict[str, Any]] = []
    listener = Listener(
        folder,
        settings(tmp_path, KAIKU_LIVE_CHUNK_SECONDS=8, KAIKU_LIVE_OVERLAP_SECONDS=1),
        on_ready=ready.append,
        make_model=lambda _: HearsAnIssueThenAStory(),
        say=lambda _: None,
    )

    while listener.listen_once(final=True):
        pass

    assert [line["text"] for line in ready[0]["lines"]] == ["Kaiku issue blue"]


def test_a_live_story_leaves_out_the_repository_it_names(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, 4.0)
    spoken = "Kaiku start user story build in other hello Kaiku stop user story"

    class HearsAStory:
        def __init__(self) -> None:
            self.cuts = 0

        def transcribe(
            self,
            audio: str,
            *,
            beam_size: int,
            initial_prompt: str,
            word_timestamps: bool,
            vad_filter: bool,
        ) -> tuple[Iterable[WhisperSegment], object]:
            self.cuts += 1
            if self.cuts > 1:
                return iter([]), None
            heard: list[WhisperWord] = [
                HeardWord(f" {text}", 0.1 + i * 0.1, 0.15 + i * 0.1)
                for i, text in enumerate(spoken.split())
            ]
            return iter([HeardSegment(heard)]), None

    handed: list[dict[str, Any]] = []
    env = tmp_path / ".env"
    env.write_text("KAIKU_BUILDERS=Mark,Ana\n", encoding="utf-8")
    listener = Listener(
        folder,
        load_settings(env),
        on_story=handed.append,
        make_model=lambda _: HearsAStory(),
        say=lambda _: None,
        spoken={("other",): "other-app"},
    )

    while listener.listen_once(final=True):
        pass

    (entry,) = handed
    assert entry["repository"] == "other-app"
    assert [line["text"] for line in entry["lines"]] == ["hello"]


class HearsScripts:
    """Hears each person's script, in chunks of 30 seconds with 10 either side."""

    def __init__(self, scripts: dict[str, list[tuple[str, float]]]) -> None:
        self.scripts = scripts
        self.cuts = dict.fromkeys(scripts, 0)

    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        initial_prompt: str,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> tuple[Iterable[WhisperSegment], object]:
        who = Path(audio).stem
        cut_from = max(0, self.cuts[who] * 30 - 10)
        self.cuts[who] += 1
        heard: list[WhisperWord] = [
            HeardWord(f" {text}", at - cut_from, at - cut_from + 0.4)
            for text, at in self.scripts[who]
            if at >= cut_from
        ]

        return iter([HeardSegment(heard)]), None


def spread(text: str, start: float) -> list[tuple[str, float]]:
    """Each word half a second after the last, from a time in its own file."""
    return [(word, start + i * 0.5) for i, word in enumerate(text.split())]


def builder_joins_late(folder: Path, builders: str) -> tuple[Listener, list[dict[str, Any]]]:
    """Bo talks from 0s. Ana joins at 20s, and starts a story at 111s in the meeting.

    Bo raises an issue at 25s and never stops talking. Both are recorded to
    130s, so Bo is transcribed to 120s, and Ana only to 110s.
    """
    people = [("Bo", "bo.webm", "14:00:00"), ("Ana", "ana.webm", "14:00:20")]
    manifest = {
        "date": "2026-12-04",
        "participants": [
            {"name": name, "audio": audio, "started_at": f"2026-12-04T{at}Z"}
            for name, audio, at in people
        ],
    }
    (folder / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")
    record(folder / "bo.webm", 130.0)
    record(folder / "ana.webm", 110.0)

    bo = spread("Kaiku issue make it blue", 25.0)
    bo += [("more", float(at)) for at in range(28, 113, 2)]
    bo += [("private", float(at)) for at in range(114, 120)]
    ana = spread("Kaiku start user story build", 91.0)

    env = folder / ".env"
    env.write_text(f"KAIKU_BUILDERS={builders}\n", encoding="utf-8")
    ready: list[dict[str, Any]] = []
    listener = Listener(
        folder,
        load_settings(env),
        on_ready=ready.append,
        make_model=lambda _: HearsScripts({"bo": bo, "ana": ana}),
        say=lambda _: None,
    )

    return listener, ready


def words_in(entry: dict[str, Any]) -> list[str]:
    return " ".join(line["text"] for line in entry["lines"]).split()


def test_a_live_request_waits_for_a_builder_who_may_have_started_a_story(tmp_path: Path) -> None:
    listener, ready = builder_joins_late(tmp_path, "Ana")

    while listener.listen_once():
        pass
    assert (listener.streams["Bo"].next_start, listener.streams["Ana"].next_start) == (120, 90)
    assert ready == []

    record(tmp_path / "bo.webm", 160.0)
    record(tmp_path / "ana.webm", 140.0)
    while listener.listen_once():
        pass

    (entry,) = ready
    assert "private" not in words_in(entry)
    assert words_in(entry)[:5] == ["Kaiku", "issue", "make", "it", "blue"]


def test_a_live_request_does_not_wait_for_somebody_who_cannot_start_a_story(
    tmp_path: Path,
) -> None:
    listener, ready = builder_joins_late(tmp_path, "Cy")

    while listener.listen_once():
        pass

    assert len(ready) == 1


def test_a_live_request_never_goes_past_what_a_builder_was_heard_to(tmp_path: Path) -> None:
    listener, ready = builder_joins_late(tmp_path, "Ana")
    # A shorter wait: the request is ready before Ana's story is transcribed.
    listener.settings = replace(listener.settings, live_wait_seconds=70)

    while listener.listen_once():
        pass

    (entry,) = ready
    assert "private" not in words_in(entry)
    assert all(line["at"] < 110 for line in entry["lines"])


def test_a_request_held_for_a_builder_who_left_is_ready_when_the_call_ends(
    tmp_path: Path,
) -> None:
    listener, ready = builder_joins_late(tmp_path, "Ana")

    while listener.listen_once():
        pass
    assert ready == []
    while listener.listen_once(final=True):
        pass

    (entry,) = ready
    assert "private" not in words_in(entry)


def test_story_marks_heard_live_are_remembered_for_the_final_pass(tmp_path: Path) -> None:
    listener, _ = builder_joins_late(tmp_path, "Ana")
    assert story_cuts(tmp_path) == []

    while listener.listen_once(final=True):
        pass

    assert story_cuts(tmp_path) == [111.0]
