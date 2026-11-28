"""Tests for kaiku.live.chunks, with a stand-in for Whisper and a short made-up recording."""

import json
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path

import pytest

from kaiku.live.chunks import (
    Chunk,
    LiveStream,
    audio_seconds,
    chunk_at,
    cut_audio,
    keep_words,
    measure_speed,
)
from kaiku.settings import DEFAULTS, Settings, load_settings
from kaiku.transcribe.whisper import WhisperSegment, WhisperWord, Word


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def settings(tmp_path: Path, chunk: int = 30, overlap: int = 10) -> Settings:
    env = tmp_path / ".env"
    env.write_text(
        f"KAIKU_LIVE_CHUNK_SECONDS={chunk}\nKAIKU_LIVE_OVERLAP_SECONDS={overlap}\n",
        encoding="utf-8",
    )

    return load_settings(env)


def recording(path: Path, seconds: float) -> Path:
    """A short Opus recording in WebM, as a browser's MediaRecorder writes."""
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={seconds}",
        "-c:a",
        "libopus",
        str(path),
    ]
    subprocess.run(command, check=True)

    return path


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


class FakeModel:
    """Hears the same word one second into every cut it is given."""

    def __init__(self) -> None:
        self.cuts: list[str] = []

    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        initial_prompt: str,
        word_timestamps: bool,
        vad_filter: bool,
    ) -> tuple[Iterable[WhisperSegment], object]:
        self.cuts.append(audio)
        segment = HeardSegment([HeardWord(" hello", 1.0, 1.4)])

        return iter([segment]), None


def test_a_chunk_is_cut_with_its_overlap_either_side(tmp_path: Path) -> None:
    chunk = chunk_at(60.0, settings(tmp_path))

    assert (chunk.start, chunk.end) == (60.0, 90.0)
    assert (chunk.cut_from, chunk.cut_to) == (50.0, 100.0)


def test_the_first_chunk_cannot_start_its_cut_before_the_file(tmp_path: Path) -> None:
    chunk = chunk_at(0.0, settings(tmp_path))

    assert (chunk.cut_from, chunk.cut_to) == (0.0, 40.0)


def test_ffmpeg_cuts_the_chunk_into_a_mono_16_khz_wav(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(command))
        Path(command[-1]).write_bytes(b"wav")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    out = cut_audio(
        tmp_path / "ana.webm",
        Chunk(start=60.0, length=30.0, overlap=10.0),
        tmp_path / "live" / "ana.wav",
        run=run,
        which=lambda name: f"/bin/{name}",
    )

    command = calls[0]
    assert out == tmp_path / "live" / "ana.wav"
    assert command[command.index("-ss") + 1] == "50.000"
    assert command[command.index("-t") + 1] == "50.000"
    assert command[command.index("-ac") + 1] == "1"
    assert command[command.index("-ar") + 1] == "16000"


CHUNK = Chunk(start=30.0, length=30.0, overlap=10.0)  # cut from 20s to 70s


def test_only_words_whose_middle_is_in_the_chunk_are_kept_in_file_time() -> None:
    heard = [
        Word("before", 5.0, 9.0),  # middle 27s: the chunk before's
        Word("first", 10.0, 10.4),  # middle 30.2s: kept
        Word("last", 39.5, 39.9),  # middle 59.7s: kept
        Word("after", 40.0, 40.4),  # middle 60.2s: the chunk after's
    ]

    kept = keep_words(heard, CHUNK)

    assert [(w.text, w.start, w.end) for w in kept] == [
        ("first", 30.0, 30.4),
        ("last", 59.5, 59.9),
    ]


def test_a_word_with_its_middle_on_the_start_is_kept_and_on_the_end_is_not() -> None:
    on_start = Word("start", 9.8, 10.2)  # middle exactly 30s
    on_end = Word("end", 39.8, 40.2)  # middle exactly 60s

    assert [w.text for w in keep_words([on_start, on_end], CHUNK)] == ["start"]


def test_a_word_straddling_an_edge_is_kept_by_exactly_one_chunk() -> None:
    # "issue" runs from 59.6s to 60.6s in the file, across the edge at 60s.
    first = Chunk(start=30.0, length=30.0, overlap=10.0)
    second = Chunk(start=60.0, length=30.0, overlap=10.0)
    in_first = Word("issue", 59.6 - first.cut_from, 60.6 - first.cut_from)
    in_second = Word("issue", 59.6 - second.cut_from, 60.6 - second.cut_from)

    kept = keep_words([in_first], first) + keep_words([in_second], second)

    assert [(w.text, round(w.start, 1)) for w in kept] == [("issue", 59.6)]


def test_the_audio_so_far_is_read_from_the_packets(tmp_path: Path) -> None:
    seconds = audio_seconds(recording(tmp_path / "ana.webm", 5.0))

    assert seconds == pytest.approx(5.0, abs=0.1)


def test_a_file_not_written_yet_holds_no_audio(tmp_path: Path) -> None:
    assert audio_seconds(tmp_path / "nobody.webm") == 0.0


def test_a_chunk_waits_until_the_file_holds_its_overlap_after(tmp_path: Path) -> None:
    the_settings = settings(tmp_path, chunk=3, overlap=1)
    audio = recording(tmp_path / "ana.webm", 5.0)
    stream = LiveStream("Ana", audio, tmp_path, "base.en")
    model = FakeModel()

    first = stream.step(model, the_settings)  # 0s to 3s, needs 4s: there are 5
    second = stream.step(model, the_settings)  # 3s to 6s, needs 7s: wait

    assert (first, second) == (True, False)
    assert stream.next_start == 3.0
    assert len(model.cuts) == 1


def test_the_final_chunk_takes_what_is_left_then_stops(tmp_path: Path) -> None:
    the_settings = settings(tmp_path, chunk=3, overlap=1)
    stream = LiveStream("Ana", recording(tmp_path / "ana.webm", 5.0), tmp_path, "base.en")
    model = FakeModel()

    steps = [stream.step(model, the_settings, final=True) for _ in range(3)]

    assert steps == [True, True, False]
    # The fake hears "hello" 1s into each cut: 1s into the first, 3s into the second.
    assert [(w.text, w.start) for w in stream.words] == [("hello", 1.0), ("hello", 3.0)]


def test_the_words_are_saved_as_a_transcript_as_they_arrive(tmp_path: Path) -> None:
    the_settings = settings(tmp_path, chunk=3, overlap=1)
    stream = LiveStream("Ana", recording(tmp_path / "ana.webm", 5.0), tmp_path, "base.en")

    stream.step(FakeModel(), the_settings)

    saved = json.loads((tmp_path / "live" / "transcripts" / "ana.json").read_text("utf-8"))
    assert saved["speaker"] == "Ana"
    assert saved["words"] == [{"text": "hello", "start": 1.0, "end": 1.4}]
    assert not (tmp_path / "live" / "chunks" / "ana.wav").exists()


def test_the_speed_is_audio_seconds_per_second_of_work(tmp_path: Path) -> None:
    the_settings = settings(tmp_path, chunk=3, overlap=1)
    audio = recording(tmp_path / "ana.webm", 5.0)
    ticks = iter([100.0, 102.0])

    speed = measure_speed(
        audio, "Ana", tmp_path, the_settings, FakeModel(), clock=lambda: next(ticks)
    )

    assert speed == pytest.approx(2.5, abs=0.1)
