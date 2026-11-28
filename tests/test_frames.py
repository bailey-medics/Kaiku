"""Tests for kaiku.frames, with a stand-in for ffmpeg."""

import struct
import subprocess
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from kaiku.frames import (
    Box,
    FramesError,
    crop_path,
    cut_crop,
    extract_frame,
    frame_path,
    frame_size,
    screen_time,
)
from kaiku.meeting import Meeting, Participant, Screen

START = datetime(2026, 12, 4, 14, 0, 0, tzinfo=UTC)


def meeting(folder: Path, screen_after: float) -> Meeting:
    ana = Participant("Ana", folder / "ana.webm", START)
    screen = Screen(folder / "screen.webm", START + timedelta(seconds=screen_after))

    return Meeting(folder=folder, date=date(2026, 12, 4), participants=(ana,), screen=screen)


def test_the_time_allows_for_the_screen_starting_late(tmp_path: Path) -> None:
    assert screen_time(meeting(tmp_path, screen_after=2.5), 10.0) == 7.5


def test_a_time_before_the_screen_began_has_no_screen_time(tmp_path: Path) -> None:
    assert screen_time(meeting(tmp_path, screen_after=5.0), 3.0) is None


def test_a_trigger_before_the_share_starts_gets_no_frame_and_no_ffmpeg(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=5.0)

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        raise AssertionError("ffmpeg must not run")

    frame = extract_frame(
        the_meeting, 3.0, frame_path(the_meeting, 1), run=run, which=lambda _: "/bin/ffmpeg"
    )

    assert frame is None


def test_a_meeting_with_no_screen_share_gets_no_frame(tmp_path: Path) -> None:
    ana = Participant("Ana", tmp_path / "ana.webm", START)
    the_meeting = Meeting(tmp_path, date(2026, 12, 4), (ana,), None)

    assert screen_time(the_meeting, 10.0) is None
    assert extract_frame(the_meeting, 10.0, frame_path(the_meeting, 1)) is None


def test_a_share_that_ended_before_the_trigger_gets_no_frame(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=0.0)

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        # ffmpeg succeeds but writes nothing for a time past the end of the file.
        return subprocess.CompletedProcess(command, 0, b"", b"")

    frame = extract_frame(
        the_meeting, 900.0, frame_path(the_meeting, 1), run=run, which=lambda _: "/bin/ffmpeg"
    )

    assert frame is None


def png(path: Path, width: int, height: int) -> Path:
    header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
    path.write_bytes(header + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00")

    return path


def test_the_frame_size_is_read_from_the_png(tmp_path: Path) -> None:
    assert frame_size(png(tmp_path / "1.png", 1536, 752)) == (1536, 752)


def test_a_file_that_is_not_a_png_has_no_size(tmp_path: Path) -> None:
    (tmp_path / "1.png").write_bytes(b"not a picture")

    with pytest.raises(FramesError, match="not a PNG"):
        frame_size(tmp_path / "1.png")


def test_the_crop_is_cut_with_the_crop_filter(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=0.0)
    calls: list[list[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(command))
        Path(command[-1]).write_bytes(b"png")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    out = cut_crop(
        frame_path(the_meeting, 2),
        Box(x=10, y=20, width=480, height=320),
        crop_path(the_meeting, 2),
        run=run,
        which=lambda _: "/bin/ffmpeg",
    )

    assert out == tmp_path / "frames" / "2-crop.png"
    command = calls[0]
    assert command[command.index("-i") + 1] == str(tmp_path / "frames" / "2.png")
    assert command[command.index("-vf") + 1] == "crop=480:320:10:20"


def test_a_failed_crop_is_reported(tmp_path: Path) -> None:
    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, 1, b"", b"bad crop")

    with pytest.raises(FramesError, match="could not crop 1.png: bad crop"):
        cut_crop(
            tmp_path / "1.png",
            Box(0, 0, 10, 10),
            tmp_path / "1-crop.png",
            run=run,
            which=lambda _: "/bin/ffmpeg",
        )


def test_ffmpeg_is_asked_for_one_frame_at_the_screen_time(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=2.5)
    calls: list[list[str]] = []

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(command))
        Path(command[-1]).write_bytes(b"png")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    out = extract_frame(
        the_meeting, 10.0, frame_path(the_meeting, 1), run=run, which=lambda _: "/bin/ffmpeg"
    )

    assert out == tmp_path / "frames" / "1.png"
    command = calls[0]
    assert command[0] == "/bin/ffmpeg"
    assert command[command.index("-i") + 1] == str(tmp_path / "screen.webm")
    assert command[command.index("-ss") + 1] == "7.500"
    assert command[command.index("-frames:v") + 1] == "1"


def test_a_missing_ffmpeg_is_refused_with_the_install_command(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=0.0)

    with pytest.raises(FramesError, match="sudo apt install ffmpeg"):
        extract_frame(the_meeting, 1.0, frame_path(the_meeting, 1), which=lambda _: None)


def test_an_ffmpeg_failure_is_reported(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path, screen_after=0.0)

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, 1, b"", b"no such file")

    with pytest.raises(FramesError, match="no such file"):
        extract_frame(
            the_meeting, 1.0, frame_path(the_meeting, 1), run=run, which=lambda _: "/bin/ffmpeg"
        )
