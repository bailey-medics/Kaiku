"""Frames from the screen share, at the moment of each request, and their crops.

A request gets a frame only while a screen was being shared: with no share
in the meeting, or a share that began after the request or ended before it,
there is no frame and the issue has no screenshot.
"""

import shutil
import struct
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from kaiku.meeting import Meeting
from kaiku.transcribe.timeline import offset_seconds

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class FramesError(Exception):
    """A frame could not be taken or cropped. The message says why."""


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[bytes]]


@dataclass(frozen=True)
class Box:
    """A rectangle in a frame's own pixels."""

    x: int
    y: int
    width: int
    height: int


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, check=False)


def _ffmpeg(which: Callable[[str], str | None]) -> str:
    ffmpeg = which("ffmpeg")
    if ffmpeg is None:
        raise FramesError("ffmpeg is not installed. Install it with: sudo apt install ffmpeg")

    return ffmpeg


def screen_time(meeting: Meeting, at: float) -> float | None:
    """A meeting time as a time in the screen file, or None if no screen was shared yet."""
    if meeting.screen is None:
        return None

    seconds = at - offset_seconds(meeting, meeting.screen.started_at)
    if seconds < 0:
        return None

    return seconds


def frame_path(meeting: Meeting, number: int) -> Path:
    return meeting.folder / "frames" / f"{number}.png"


def crop_path(meeting: Meeting, number: int) -> Path:
    return meeting.folder / "frames" / f"{number}-crop.png"


def frame_size(path: Path) -> tuple[int, int]:
    """A PNG's width and height, read from its header."""
    with open(path, "rb") as image:
        header = image.read(24)

    if len(header) < 24 or not header.startswith(PNG_SIGNATURE):
        raise FramesError(f"{path.name} is not a PNG.")

    width, height = struct.unpack(">II", header[16:24])

    return int(width), int(height)


def extract_frame(
    meeting: Meeting,
    at: float,
    out: Path,
    *,
    run: Runner = _run,
    which: Callable[[str], str | None] = shutil.which,
) -> Path | None:
    """Save the screen share's frame at a meeting time as a PNG, or None if none was shared."""
    seconds = screen_time(meeting, at)
    if meeting.screen is None or seconds is None:
        return None

    ffmpeg = _ffmpeg(which)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)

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
        f"{seconds:.3f}",
        "-frames:v",
        "1",
        str(out),
    ]

    result = run(command)
    if result.returncode != 0:
        error = result.stderr.decode(errors="replace").strip()
        raise FramesError(f"ffmpeg could not take a frame at {at:.1f}s: {error}")

    # ffmpeg succeeds but writes nothing for a time past the end of the file:
    # the share had ended before the request.
    if not out.is_file():
        return None

    return out


def cut_crop(
    frame: Path,
    box: Box,
    out: Path,
    *,
    run: Runner = _run,
    which: Callable[[str], str | None] = shutil.which,
) -> Path:
    """Save the part of a frame inside box as a PNG."""
    ffmpeg = _ffmpeg(which)
    out.parent.mkdir(parents=True, exist_ok=True)

    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(frame),
        "-vf",
        f"crop={box.width}:{box.height}:{box.x}:{box.y}",
        "-frames:v",
        "1",
        str(out),
    ]

    result = run(command)
    if result.returncode != 0 or not out.is_file():
        error = result.stderr.decode(errors="replace").strip()
        raise FramesError(f"ffmpeg could not crop {frame.name}: {error}")

    return out
