"""Tests for the `kaiku` command."""

import json
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path

import pytest

from kaiku.cli import choose_mode, main
from kaiku.detect.check import TEXT_FIELDS
from kaiku.joiner.store import MeetingStore
from kaiku.live.listener import Listener
from kaiku.meeting import Meeting
from kaiku.publish import publish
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


def test_the_final_pass_after_a_live_meeting_updates_rather_than_reopens(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        words = (Word("Kaiku", 1.0, 1.3), Word("issue,", 1.4, 1.7), Word("blue", 1.8, 2.0))
        return [Transcript(speaker="Ana", model="small.en", words=words)]

    request: dict[str, object] = {field: f"the {field}" for field in TEXT_FIELDS}
    request.update(
        number=1,
        at=1.0,
        ends_at=2.0,
        crop=None,
        transcript=[{"speaker": "Ana", "at": 1.0, "text": "Kaiku issue, blue"}],
    )

    class FakeHandover:
        def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
            assert prompt is not None and "Final pass after a live meeting" in prompt
            # Claude rewrites the request with more detail, and drops the issue number.
            rewritten = {**request, "summary": "Ana asked for it blue, with a border."}
            (folder / "requests" / "1.json").write_text(json.dumps(rewritten), encoding="utf-8")

    calls: list[list[str]] = []

    def gh(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        calls.append(list(command))
        return subprocess.CompletedProcess(command, 0, "Old body\n", "")

    def fake_publish(meeting: Meeting, repo: str, *, dry_run: bool) -> list[str]:
        return publish(meeting, repo, dry_run=dry_run, run=gh)

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    monkeypatch.setattr("kaiku.cli.Handover", FakeHandover)
    monkeypatch.setattr("kaiku.cli.publish", fake_publish)
    (tmp_path / "ana.webm").write_bytes(b"audio")
    manifest = {
        "date": "2026-12-04",
        "participants": [
            {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:00Z"}
        ],
    }
    (tmp_path / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "live").mkdir()
    live_entry = {"number": 1, "speaker": "Ana", "at": 1.2, "heard": "Kaiku"}
    (tmp_path / "live" / "triggers.json").write_text(json.dumps([live_entry]), encoding="utf-8")
    (tmp_path / "requests").mkdir()
    published = {**request, "issue": 42, "issue_url": "https://github.com/x/turva/issues/42"}
    published["published_hash"] = "what was published during the call"
    (tmp_path / "requests" / "1.json").write_text(json.dumps(published), encoding="utf-8")

    assert main(["process", str(tmp_path)]) == 0

    assert [call[2] for call in calls] == ["view", "edit"]
    assert calls[1][3] == "42"
    saved = json.loads((tmp_path / "requests" / "1.json").read_text(encoding="utf-8"))
    assert saved["issue"] == 42
    assert "Matched against the 1 found during the call." in capsys.readouterr().out


def test_a_business_meeting_is_transcribed_then_stops_until_it_is_built(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        heard = ["Kaiku", "action", "call", "Bo", "Kaiku", "issue", "blue"]
        words = tuple(Word(text, i * 0.5, i * 0.5 + 0.3) for i, text in enumerate(heard))
        return [Transcript(speaker="Ana", model="small.en", words=words)]

    class NoHandover:
        def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
            raise AssertionError("a business meeting must not be handed over yet")

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    monkeypatch.setattr("kaiku.cli.Handover", NoHandover)
    (tmp_path / "ana.webm").write_bytes(b"audio")
    manifest = {
        "date": "2026-12-04",
        "purpose": "business",
        "participants": [
            {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:00Z"}
        ],
    }
    (tmp_path / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")

    assert main(["process", str(tmp_path)]) == 0

    out = capsys.readouterr().out
    assert 'Found 1 "Kaiku action" request.' in out
    assert "Business meetings are not built yet" in out
    entries = json.loads((tmp_path / "triggers.json").read_text(encoding="utf-8"))
    assert [e["kind"] for e in entries] == ["action", "issue"]


def test_join_records_a_business_meeting_in_the_same_room(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    links: list[str] = []
    purposes: list[str] = []

    async def nobody(link: str, store: MeetingStore, *, finished: object) -> int:
        links.append(link)
        purposes.append(store.purpose)
        return 0

    monkeypatch.setattr("kaiku.cli.record", nobody)
    monkeypatch.setenv("KAIKU_ROOM_LINK", "https://example.invalid/?scene=0")

    assert main(["join", "--recordings", str(tmp_path), "--purpose", "business"]) == 0
    assert links == ["https://example.invalid/?scene=0"]
    assert purposes == ["business"]
    assert "for a business meeting" in capsys.readouterr().out


def test_join_refuses_an_unknown_purpose() -> None:
    with pytest.raises(SystemExit):
        main(["join", "--purpose", "party"])
