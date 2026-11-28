"""Tests for the `kaiku` command."""

import json
from pathlib import Path

import pytest

from kaiku.cli import main
from kaiku.meeting import Meeting
from kaiku.settings import DEFAULTS, Settings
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
