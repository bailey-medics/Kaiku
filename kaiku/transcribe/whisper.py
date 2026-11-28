"""Run Whisper on each participant's audio, and keep the transcripts.

Each audio file belongs to one person, so every word carries its speaker
without any diarisation. Transcripts are written to
<meeting folder>/transcripts/<name>.json and reused on a later run, because
transcription is the slow step.
"""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from kaiku.meeting import Meeting, Participant
from kaiku.settings import Settings

# Whisper is told to expect the trigger phrase, so it hears "Kaiku" more often.
INITIAL_PROMPT = "Kaiku issue."


@dataclass(frozen=True)
class Word:
    """One word, with its time in seconds from the start of its own file."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Transcript:
    speaker: str
    model: str
    words: tuple[Word, ...]


class WhisperWord(Protocol):
    word: str
    start: float
    end: float


class WhisperSegment(Protocol):
    @property
    def words(self) -> Iterable[WhisperWord] | None: ...


class WhisperModel(Protocol):
    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        initial_prompt: str,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> tuple[Iterable[WhisperSegment], object]: ...


ModelFactory = Callable[[Settings], WhisperModel]


def faster_whisper_model(settings: Settings) -> WhisperModel:
    """The real model, on the CPU, as the settings say."""
    from faster_whisper import WhisperModel as FasterWhisperModel

    model: WhisperModel = FasterWhisperModel(
        settings.whisper_model, device="cpu", compute_type=settings.whisper_compute_type
    )

    return model


def speaker_file_name(speaker: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", speaker.lower()).strip("-") + ".json"


def transcript_path(meeting: Meeting, participant: Participant) -> Path:
    return meeting.folder / "transcripts" / speaker_file_name(participant.name)


def transcribe_audio(
    model: WhisperModel, settings: Settings, audio: Path, speaker: str
) -> Transcript:
    # Without the VAD (voice activity detection) filter, Whisper can skip
    # whole seconds of speech in a long file, "Kaiku issue" included. The
    # filter cuts out the silence first, and the word times still count from
    # the start of the file.
    segments, _info = model.transcribe(
        str(audio),
        beam_size=settings.whisper_beam_size,
        initial_prompt=INITIAL_PROMPT,
        word_timestamps=True,
        vad_filter=True,
    )

    words: list[Word] = []
    for segment in segments:
        for word in segment.words or ():
            text = word.word.strip()
            if text:
                words.append(Word(text=text, start=float(word.start), end=float(word.end)))

    return Transcript(speaker=speaker, model=settings.whisper_model, words=tuple(words))


def save_transcript(transcript: Transcript, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(transcript), indent=1), encoding="utf-8")


def load_transcript(path: Path) -> Transcript:
    data = json.loads(path.read_text(encoding="utf-8"))
    words = tuple(Word(text=w["text"], start=w["start"], end=w["end"]) for w in data["words"])

    return Transcript(speaker=data["speaker"], model=data["model"], words=words)


def transcribe_meeting(
    meeting: Meeting,
    settings: Settings,
    *,
    fresh: bool = False,
    make_model: ModelFactory = faster_whisper_model,
) -> list[Transcript]:
    """A transcript for each participant, reusing saved ones unless fresh."""
    model: WhisperModel | None = None
    transcripts: list[Transcript] = []

    for participant in meeting.participants:
        path = transcript_path(meeting, participant)
        if path.is_file() and not fresh:
            transcripts.append(load_transcript(path))
            continue

        if model is None:
            model = make_model(settings)

        transcript = transcribe_audio(model, settings, participant.audio, participant.name)
        save_transcript(transcript, path)
        transcripts.append(transcript)

    return transcripts
