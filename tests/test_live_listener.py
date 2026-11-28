"""Tests for kaiku.live.listener, with made-up timelines and meetings."""

import json
import subprocess
from collections.abc import Iterable
from pathlib import Path

import pytest

from kaiku.detect.trigger import Trigger
from kaiku.live.listener import Listener, LiveTrigger, TriggerBook, is_ready
from kaiku.settings import DEFAULTS, Settings, load_settings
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


def meeting_folder(folder: Path, seconds: float) -> Path:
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
            str(folder / "ana.webm"),
        ],
        check=True,
    )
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
