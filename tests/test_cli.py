"""Tests for the `kaiku` command."""

import json
import threading
from pathlib import Path

import pytest

from kaiku.cli import choose_mode, main
from kaiku.joiner.store import MeetingStore
from kaiku.live.listener import Listener
from kaiku.meeting import Meeting
from kaiku.settings import DEFAULTS, Mode, Settings
from kaiku.transcribe.whisper import Transcript, Word


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def test_process_says_what_it_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        return [Transcript(speaker="Ana", model="tiny.en", words=(Word("Hello", 0.0, 0.4),))]

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    (tmp_path / "ana.webm").write_bytes(b"audio")
    (tmp_path / "screen.webm").write_bytes(b"video")
    (tmp_path / "meeting.json").write_text(
        json.dumps(
            {
                "date": "2026-12-04",
                "participants": [
                    {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:03Z"}
                ],
                "screen": {"video": "screen.webm", "started_at": "2026-12-04T14:00:05Z"},
            }
        ),
        encoding="utf-8",
    )

    assert main(["process", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 participant (Ana)" in out
    assert "Transcribed Ana: 1 word." in out


def test_process_reports_a_bad_folder_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["process", str(tmp_path)]) == 1
    assert "no meeting.json" in capsys.readouterr().err


def test_process_takes_a_meeting_with_no_screen_share(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        return [Transcript(speaker="Ana", model="tiny.en", words=(Word("Hello", 0.0, 0.4),))]

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    (tmp_path / "ana.webm").write_bytes(b"audio")
    (tmp_path / "meeting.json").write_text(
        json.dumps(
            {
                "date": "2026-12-04",
                "participants": [
                    {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:03Z"}
                ],
            }
        ),
        encoding="utf-8",
    )

    assert main(["process", str(tmp_path)]) == 0
    assert "Screen share: none." in capsys.readouterr().out


@pytest.mark.parametrize(
    ("setting", "flag", "expected"),
    [
        ("after", None, "after"),
        ("live", None, "live"),
        ("after", "live", "live"),
        ("live", "after", "after"),
    ],
)
def test_a_flag_overrides_the_mode_setting(
    setting: Mode, flag: Mode | None, expected: Mode
) -> None:
    assert choose_mode(setting, flag) == expected


def join_with_nobody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str], mode: str
) -> None:
    async def nobody(link: str, store: MeetingStore, *, finished: object) -> int:
        return 0

    monkeypatch.setattr("kaiku.cli.record", nobody)
    monkeypatch.setenv("KAIKU_ROOM_LINK", "https://example.invalid/?scene=0")
    monkeypatch.setenv("KAIKU_MODE", mode)

    assert main(["join", "--recordings", str(tmp_path), *argv]) == 0


@pytest.mark.parametrize(("mode", "argv"), [("live", []), ("after", ["--live"])])
def test_live_mode_starts_the_listener_and_stops_it_after_the_call(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    argv: list[str],
) -> None:
    started: list[Path] = []
    stop = threading.Event()

    def fake_start(listener: Listener) -> tuple[threading.Thread, threading.Event]:
        started.append(listener.folder)
        thread = threading.Thread(target=lambda: None)
        thread.start()
        return thread, stop

    monkeypatch.setattr("kaiku.cli.start_listener", fake_start)

    join_with_nobody(tmp_path, monkeypatch, argv, mode)

    out = capsys.readouterr().out
    assert "Live mode opens each request's issue during the call." in out
    assert "not built yet" not in out
    assert "Nobody joined" in out
    assert len(started) == 1
    assert stop.is_set()


@pytest.mark.parametrize(("mode", "argv"), [("after", []), ("live", ["--after"])])
def test_after_mode_starts_no_listener(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    argv: list[str],
) -> None:
    def no_listener(listener: Listener) -> tuple[threading.Thread, threading.Event]:
        raise AssertionError("after mode must not listen")

    monkeypatch.setattr("kaiku.cli.start_listener", no_listener)

    join_with_nobody(tmp_path, monkeypatch, argv, mode)

    assert "Live mode" not in capsys.readouterr().out


def test_live_and_after_cannot_both_be_given(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["join", "--live", "--after"])
