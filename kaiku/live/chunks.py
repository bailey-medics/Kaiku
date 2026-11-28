"""Transcribe a growing recording in overlapping chunks.

Each chunk is `chunk` seconds of new audio, cut with `overlap` seconds of
extra audio on either side so Whisper has context at the edges. Only the
words whose middle falls inside the chunk's own span are kept, so each word
is kept by exactly one chunk: nothing is counted twice, and a word split by
an edge is still heard whole by the chunk it belongs to.
"""

import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from kaiku.settings import Settings
from kaiku.transcribe.whisper import (
    Transcript,
    WhisperModel,
    Word,
    faster_whisper_model,
    save_transcript,
    speaker_file_name,
    transcribe_audio,
)

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[bytes]]
Which = Callable[[str], str | None]


class ChunkError(Exception):
    """A chunk could not be measured or cut. The message says why."""


@dataclass(frozen=True)
class Chunk:
    """A span of a stream's file, in seconds from the file's start."""

    start: float
    length: float
    overlap: float

    @property
    def end(self) -> float:
        return self.start + self.length

    @property
    def cut_from(self) -> float:
        return max(0.0, self.start - self.overlap)

    @property
    def cut_to(self) -> float:
        return self.end + self.overlap


def chunk_at(start: float, settings: Settings) -> Chunk:
    return Chunk(
        start=start,
        length=float(settings.live_chunk_seconds),
        overlap=float(settings.live_overlap_seconds),
    )


def live_model(settings: Settings) -> WhisperModel:
    """The live pass's Whisper model, smaller than the final pass's so it keeps up."""
    return faster_whisper_model(replace(settings, whisper_model=settings.live_whisper_model))


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, check=False)


def _tool(name: str, which: Which) -> str:
    path = which(name)
    if path is None:
        raise ChunkError(f"{name} is not installed. Install it with: sudo apt install ffmpeg")

    return path


def audio_seconds(audio: Path, *, run: Runner = _run, which: Which = shutil.which) -> float:
    """How many seconds of audio the file holds so far, from its last audio packet.

    A browser's recording has no duration in its header while it is being
    written, so the packets are read instead. This reads, but does not decode.
    """
    if not audio.is_file():
        return 0.0

    command = [
        _tool("ffprobe", which),
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "packet=pts_time,duration_time",
        "-of",
        "csv=p=0",
        str(audio),
    ]

    result = run(command)
    if result.returncode != 0:
        error = result.stderr.decode(errors="replace").strip()
        raise ChunkError(f"ffprobe could not read {audio.name}: {error}")

    end = 0.0
    for line in result.stdout.decode(errors="replace").splitlines():
        parts = line.strip().split(",")
        try:
            pts = float(parts[0])
            length = float(parts[1]) if len(parts) > 1 and parts[1] else 0.0
        except ValueError:
            continue
        end = max(end, pts + length)

    return end


def cut_audio(
    audio: Path, chunk: Chunk, out: Path, *, run: Runner = _run, which: Which = shutil.which
) -> Path:
    """Cut the chunk with its overlap into a 16 kHz mono WAV, as Whisper wants."""
    out.parent.mkdir(parents=True, exist_ok=True)

    # -ss after -i decodes up to the time rather than jumping to it, because a
    # browser's recording has no index to jump with.
    command = [
        _tool("ffmpeg", which),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(audio),
        "-ss",
        f"{chunk.cut_from:.3f}",
        "-t",
        f"{chunk.cut_to - chunk.cut_from:.3f}",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(out),
    ]

    result = run(command)
    if result.returncode != 0 or not out.is_file():
        error = result.stderr.decode(errors="replace").strip()
        raise ChunkError(f"ffmpeg could not cut {audio.name} at {chunk.start:.1f}s: {error}")

    return out


def keep_words(words: Sequence[Word], chunk: Chunk) -> list[Word]:
    """The words in the chunk's own span, moved from the cut's time to the file's."""
    kept: list[Word] = []

    for word in words:
        start = word.start + chunk.cut_from
        end = word.end + chunk.cut_from
        middle = (start + end) / 2
        if chunk.start <= middle < chunk.end:
            kept.append(Word(text=word.text, start=start, end=end))

    return kept


@dataclass
class LiveStream:
    """One person's growing recording, transcribed a chunk at a time."""

    speaker: str
    audio: Path
    folder: Path
    model: str
    next_start: float = 0.0
    available: float = 0.0
    words: list[Word] = field(default_factory=list)

    @property
    def transcript_path(self) -> Path:
        return self.folder / "live" / "transcripts" / speaker_file_name(self.speaker)

    def transcript(self) -> Transcript:
        return Transcript(speaker=self.speaker, model=self.model, words=tuple(self.words))

    def step(
        self,
        model: WhisperModel,
        settings: Settings,
        *,
        final: bool = False,
        run: Runner = _run,
        which: Which = shutil.which,
    ) -> bool:
        """Transcribe the next chunk if the file holds enough audio. True if one was done.

        With final set, the recording has stopped, so a last, shorter chunk is
        transcribed with whatever audio there is.
        """
        chunk = chunk_at(self.next_start, settings)
        available = audio_seconds(self.audio, run=run, which=which)
        self.available = available

        if final:
            if available <= chunk.start:
                return False
        elif available < chunk.cut_to:
            return False

        wav = self.folder / "live" / "chunks" / f"{self.audio.stem}.wav"
        cut_audio(self.audio, chunk, wav, run=run, which=which)
        heard = transcribe_audio(model, settings, wav, self.speaker)
        wav.unlink(missing_ok=True)

        self.words.extend(keep_words(heard.words, chunk))
        self.next_start = chunk.end
        save_transcript(self.transcript(), self.transcript_path)

        return True


def measure_speed(
    audio: Path,
    speaker: str,
    folder: Path,
    settings: Settings,
    model: WhisperModel,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> float:
    """Transcribe a whole recording in live chunks: seconds of audio per second of work."""
    stream = LiveStream(speaker, audio, folder, settings.live_whisper_model)
    began = clock()

    while stream.step(model, settings, final=True):
        pass

    worked = clock() - began
    heard = min(stream.next_start, audio_seconds(audio))

    return heard / worked if worked > 0 else float("inf")
