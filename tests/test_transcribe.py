"""Tests for kaiku.transcribe.whisper, against a stand-in for the Whisper model."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from kaiku.meeting import Meeting, Participant, Screen
from kaiku.settings import Settings
from kaiku.transcribe.whisper import (
    INITIAL_PROMPT,
    WhisperModel,
    WhisperSegment,
    transcribe_meeting,
    transcript_path,
)


@dataclass
class FakeWord:
    word: str
    start: float
    end: float


@dataclass
class FakeSegment:
    words: list[FakeWord] | None


@dataclass
class FakeModel:
    by_file: dict[str, list[FakeSegment]]
    calls: list[dict[str, object]] = field(default_factory=list)

    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        initial_prompt: str,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> tuple[Iterable[WhisperSegment], object]:
        self.calls.append(
            {
                "audio": audio,
                "beam_size": beam_size,
                "initial_prompt": initial_prompt,
                "word_timestamps": word_timestamps,
                "vad_filter": vad_filter,
            }
        )

        return iter(self.by_file[Path(audio).name]), None


def settings() -> Settings:
    return Settings(
        room_link="",
        issue_repo="example/turva",
        turva_path=Path("/nowhere"),
        whisper_model="tiny.en",
        whisper_compute_type="int8",
        whisper_beam_size=3,
        keep_days=90,
        mode="after",
        live_whisper_model="tiny.en",
        live_chunk_seconds=30,
        live_overlap_seconds=10,
        live_quiet_seconds=15,
        live_wait_seconds=90,
        sheet_id="",
        drive_folder_id="",
        google_key=Path("/nowhere/key.json"),
        people=Path("/nowhere/people.json"),
    )


def meeting(folder: Path) -> Meeting:
    started = datetime(2026, 12, 4, 14, 0, 0, tzinfo=UTC)
    people = (
        Participant(name="Ana", audio=folder / "ana.webm", started_at=started),
        Participant(name="Bo Lee", audio=folder / "bo.webm", started_at=started),
    )

    return Meeting(
        folder=folder,
        date=date(2026, 12, 4),
        participants=people,
        screen=Screen(video=folder / "screen.webm", started_at=started),
    )


def fake_model() -> FakeModel:
    return FakeModel(
        by_file={
            "ana.webm": [
                FakeSegment([FakeWord(" Kaiku", 1.0, 1.4), FakeWord(" issue,", 1.4, 1.8)]),
                FakeSegment(None),
                FakeSegment([FakeWord(" ", 2.0, 2.1), FakeWord(" blue", 2.1, 2.5)]),
            ],
            "bo.webm": [FakeSegment([FakeWord(" Yes", 3.0, 3.2)])],
        }
    )


def test_each_word_lands_with_its_speaker_and_times(tmp_path: Path) -> None:
    model = fake_model()

    transcripts = transcribe_meeting(meeting(tmp_path), settings(), make_model=lambda _: model)

    ana, bo = transcripts
    assert ana.speaker == "Ana"
    assert [(w.text, w.start, w.end) for w in ana.words] == [
        ("Kaiku", 1.0, 1.4),
        ("issue,", 1.4, 1.8),
        ("blue", 2.1, 2.5),
    ]
    assert bo.speaker == "Bo Lee"
    assert [w.text for w in bo.words] == ["Yes"]


def test_whisper_is_told_to_expect_the_trigger_with_the_settings(tmp_path: Path) -> None:
    model = fake_model()

    transcribe_meeting(meeting(tmp_path), settings(), make_model=lambda _: model)

    assert model.calls[0]["initial_prompt"] == INITIAL_PROMPT
    assert "Kaiku" in INITIAL_PROMPT
    assert model.calls[0]["beam_size"] == 3
    assert model.calls[0]["word_timestamps"] is True
    assert model.calls[0]["vad_filter"] is True


def test_transcripts_are_saved_as_json_named_after_the_speaker(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)

    transcribe_meeting(the_meeting, settings(), make_model=lambda _: fake_model())

    path = transcript_path(the_meeting, the_meeting.participants[1])
    assert path == tmp_path / "transcripts" / "bo-lee.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["speaker"] == "Bo Lee"
    assert saved["model"] == "tiny.en"
    assert saved["words"] == [{"text": "Yes", "start": 3.0, "end": 3.2}]


def test_a_saved_transcript_is_reused_and_no_model_is_made(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    transcribe_meeting(the_meeting, settings(), make_model=lambda _: fake_model())

    def no_model(_: Settings) -> WhisperModel:
        raise AssertionError("the model should not be loaded")

    again = transcribe_meeting(the_meeting, settings(), make_model=no_model)

    assert [w.text for w in again[1].words] == ["Yes"]


def test_fresh_transcribes_again(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    transcribe_meeting(the_meeting, settings(), make_model=lambda _: fake_model())
    model = fake_model()

    transcribe_meeting(the_meeting, settings(), fresh=True, make_model=lambda _: model)

    assert len(model.calls) == 2
