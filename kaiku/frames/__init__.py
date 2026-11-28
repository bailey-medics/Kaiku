"""Frames from the screen share, at the moment of each request."""

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from kaiku.meeting import Meeting
from kaiku.transcribe.timeline import offset_seconds


class FramesError(Exception):
    """A frame could not be taken. The message says why."""


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[bytes]]


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, check=False)


def screen_time(meeting: Meeting, at: float) -> float:
    """A meeting time as a time in the screen file, never before its start."""
    return max(0.0, at - offset_seconds(meeting, meeting.screen.started_at))


def frame_path(meeting: Meeting, number: int) -> Path:
    return meeting.folder / "frames" / f"{number}.png"


def extract_frame(
    meeting: Meeting,
    at: float,
    out: Path,
    *,
    run: Runner = _run,
    which: Callable[[str], str | None] = shutil.which,
) -> Path:
    """Save the screen share's frame at a meeting time as a PNG."""
    ffmpeg = which("ffmpeg")
    if ffmpeg is None:
        raise FramesError("ffmpeg is not installed. Install it with: sudo apt install ffmpeg")

    out.parent.mkdir(parents=True, exist_ok=True)

    # -ss after -i decodes up to the time rather than jumping to it, because a
    # browser's recording has no index to jump with.
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(meeting.screen.video),
        "-ss",
        f"{screen_time(meeting, at):.3f}",
        "-frames:v",
        "1",
        str(out),
    ]

    result = run(command)
    if result.returncode != 0 or not out.is_file():
        error = result.stderr.decode(errors="replace").strip()
        raise FramesError(f"ffmpeg could not take a frame at {at:.1f}s: {error}")

    return out
