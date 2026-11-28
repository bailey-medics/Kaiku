"""Tests for kaiku.frames, with a stand-in for ffmpeg."""

import subprocess
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from kaiku.frames import FramesError, extract_frame, frame_path, screen_time
from kaiku.meeting import Meeting, Participant, Screen

START = datetime(2026, 12, 4, 14, 0, 0, tzinfo=UTC)


def meeting(folder: Path, screen_after: float) -> Meeting:
    ana = Participant("Ana", folder / "ana.webm", START)
    screen = Screen(folder / "screen.webm", START + timedelta(seconds=screen_after))

    return Meeting(folder=folder, date=date(2026, 12, 4), participants=(ana,), screen=screen)


def test_the_time_allows_for_the_screen_starting_late(tmp_path: Path) -> None:
    assert screen_time(meeting(tmp_path, screen_after=2.5), 10.0) == 7.5


def test_a_time_before_the_screen_began_is_its_first_frame(tmp_path: Path) -> None:
    assert screen_time(meeting(tmp_path, screen_after=5.0), 3.0) == 0.0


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
