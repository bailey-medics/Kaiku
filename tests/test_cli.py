"""Tests for the `kaiku` command."""

import json
from pathlib import Path

import pytest

from kaiku.cli import main
from kaiku.settings import DEFAULTS


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def test_process_says_what_it_found(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
    assert "1 participant (Ana)" in capsys.readouterr().out


def test_process_reports_a_bad_folder_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["process", str(tmp_path)]) == 1
    assert "no meeting.json" in capsys.readouterr().err
