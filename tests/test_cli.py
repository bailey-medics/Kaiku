"""Tests for the `kaiku` command."""

import json
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import pytest

from kaiku.builds import builds_root
from kaiku.cli import choose_mode, main
from kaiku.detect.check import TEXT_FIELDS
from kaiku.joiner.store import MeetingStore
from kaiku.live.listener import Listener
from kaiku.meeting import Meeting
from kaiku.publish import Runner, publish
from kaiku.settings import DEFAULTS, Mode, Settings
from kaiku.sheet import COLUMNS, Sheet
from kaiku.stories import HEADINGS, remember_marks
from kaiku.transcribe.whisper import Transcript, Word, save_transcript
from tests.test_build import Scripts
from tests.test_builds import RECORD, write_record
from tests.test_private import PEOPLE, made_up_build, put
from tests.test_sheet import FakeWorksheet
from tests.test_stories import GOOD, recorded, story_folder


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)
    # Set, so the token in the repository's own .env is never read here.
    monkeypatch.setenv("KAIKU_GITHUB_TOKEN", "")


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

    def fake_publish(
        meeting: Meeting, repo: str, *, dry_run: bool, run: Runner | None = None
    ) -> list[str]:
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


def test_a_business_meeting_hands_over_issues_then_actions_and_fills_the_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    said = "Kaiku action for Bo call the bank Kaiku issue make it blue the contract went off"

    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        words = tuple(Word(text, i * 0.5, i * 0.5 + 0.3) for i, text in enumerate(said.split()))
        transcript = Transcript(speaker="Ana", model="small.en", words=words)
        save_transcript(transcript, tmp_path / "transcripts" / "ana.json")
        return [transcript]

    prompts: list[str | None] = []

    class FakeClaude:
        def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
            prompts.append(prompt)
            entries = json.loads((folder / "triggers.json").read_text(encoding="utf-8"))
            if prompt is None:  # procedure.md, for the "Kaiku issue" requests
                (folder / "requests").mkdir(exist_ok=True)
                for entry in entries:
                    if entry["kind"] == "issue":
                        request: dict[str, object] = {f: f"the {f}" for f in TEXT_FIELDS}
                        request.update(
                            number=entry["number"],
                            at=entry["at"],
                            ends_at=entry["at"],
                            crop=None,
                            transcript=[{"speaker": "Ana", "at": entry["at"], "text": "make"}],
                        )
                        path = folder / "requests" / f"{entry['number']}.json"
                        path.write_text(json.dumps(request), encoding="utf-8")
                return

            (folder / "actions").mkdir(exist_ok=True)
            for entry in entries:
                if entry["kind"] == "action":
                    action = {
                        "number": entry["number"],
                        "action": "Call the bank",
                        "owner": "Bo",
                        "due": "",
                        "raised_by": "Ana",
                        "at": entry["at"],
                        "crop": None,
                        "transcript": [{"speaker": "Ana", "at": entry["at"], "text": "call"}],
                    }
                    path = folder / "actions" / f"{entry['number']}.json"
                    path.write_text(json.dumps(action), encoding="utf-8")
            ticks = [{"id": "1", "status": "done", "quote": "the contract went off"}]
            (folder / "ticks.json").write_text(json.dumps(ticks), encoding="utf-8")

    worksheet = FakeWorksheet([list(COLUMNS), ["1", "Send the contract", "Ana", "", "Open"]])
    opened: list[str] = []

    def fake_publish(
        meeting: Meeting, repo: str, *, dry_run: bool, run: Runner | None = None
    ) -> list[str]:
        opened.append(meeting.folder.name)
        return []

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    monkeypatch.setattr("kaiku.cli.Handover", FakeClaude)
    monkeypatch.setattr("kaiku.cli.publish", fake_publish)
    monkeypatch.setattr("kaiku.cli.open_sheet", lambda settings: Sheet(worksheet))
    monkeypatch.setattr("kaiku.cli.drive_uploader", lambda settings: None)
    monkeypatch.setenv("KAIKU_PEOPLE", str(tmp_path / "no-people.json"))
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

    assert prompts[0] is None
    assert prompts[1] is not None and "procedure-business.md" in prompts[1]
    assert opened == [tmp_path.name]
    assert worksheet.rows[1][COLUMNS.index("Status")] == "Done"
    assert worksheet.rows[2][:3] == ["2", "Call the bank", "Bo"]
    out = capsys.readouterr().out
    assert 'Found 1 "Kaiku action" request.' in out
    assert "Claude wrote 1 action and 1 tick." in out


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


def a_gh(folder: Path, prints: str) -> str:
    """A stand-in gh whose `gh auth token` prints this."""
    script = folder / "fake-gh"
    script.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "{prints}"\n', encoding="utf-8")
    script.chmod(0o755)

    return str(script)


def test_process_stops_before_transcribing_when_gh_swaps_the_token(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def never(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        raise AssertionError("transcribed")

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", never)
    monkeypatch.setenv("KAIKU_GITHUB_TOKEN", "made-up-token")
    monkeypatch.setenv("KAIKU_GH", a_gh(tmp_path, "the-wrappers-token"))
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

    assert main(["process", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "does not use KAIKU_GITHUB_TOKEN" in err
    assert "made-up-token" not in err


def test_gh_check_passes_a_gh_that_uses_the_token(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = a_gh(tmp_path, "$GH_TOKEN")
    monkeypatch.setenv("KAIKU_GITHUB_TOKEN", "made-up-token")
    monkeypatch.setenv("KAIKU_GH", gh)

    assert main(["gh-check"]) == 0
    assert capsys.readouterr().out == f"{gh} uses KAIKU_GITHUB_TOKEN.\n"


def test_gh_check_with_no_token_says_gh_uses_its_own_sign_in(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["gh-check"]) == 0
    assert "uses its own sign-in" in capsys.readouterr().out


def story_meeting(folder: Path, monkeypatch: pytest.MonkeyPatch, said: str) -> None:
    """A meeting with one person, Ana, who says each word a second after the last."""
    spoken = tuple(Word(word, float(i), i + 0.5) for i, word in enumerate(said.split()))

    def fake_transcribe(meeting: Meeting, settings: Settings, *, fresh: bool) -> list[Transcript]:
        return [Transcript(speaker="Ana", model="tiny.en", words=spoken)]

    monkeypatch.setattr("kaiku.cli.transcribe_meeting", fake_transcribe)
    (folder / "ana.webm").write_bytes(b"audio")
    person = {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:03Z"}
    manifest = {"date": "2026-12-04", "participants": [person]}
    (folder / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")


def write_stories_as_claude(
    monkeypatch: pytest.MonkeyPatch, text: str | None = None
) -> list[str | None]:
    """Stand in for Claude, writing the text for every story. Returns the prompts it was given."""
    body = "\n\n".join(f"## {heading}\n\nNothing was said." for heading in HEADINGS)
    story = text if text is not None else f"# A story\n\n{body}\n"
    prompts: list[str | None] = []

    class FakeClaude:
        def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
            prompts.append(prompt)
            heard = json.loads((folder / "stories.json").read_text(encoding="utf-8"))
            (folder / "stories").mkdir(exist_ok=True)
            for entry in heard["stories"]:
                path = folder / "stories" / f"{entry['number']}.md"
                path.write_text(story, encoding="utf-8")

    monkeypatch.setattr("kaiku.cli.Handover", FakeClaude)

    return prompts


def test_process_writes_a_story_from_somebody_allowed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi Kaiku stop user story")
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    prompts = write_stories_as_claude(monkeypatch)

    assert main(["process", str(tmp_path)]) == 0

    out = capsys.readouterr().out
    assert len(prompts) == 1
    assert prompts[0] is not None and "procedure-story.md" in prompts[0]
    assert "Claude wrote 1 good user story." in out
    assert "Found 1 user story." in out
    assert "Wrote stories.json." in out
    assert "Ana, story-start" in out
    written = json.loads((tmp_path / "stories.json").read_text(encoding="utf-8"))
    assert [line["text"] for line in written["stories"][0]["lines"]] == ["hi"]


def test_process_says_why_a_start_was_ignored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi")
    prompts = write_stories_as_claude(monkeypatch)

    assert main(["process", str(tmp_path)]) == 0

    out = capsys.readouterr().out
    assert "Found 0 user stories." in out
    assert "Ignored story-start at 0.0s from Ana: not allowed to start a story." in out
    assert prompts == []
    assert not (tmp_path / "stories.json").exists()


@pytest.mark.parametrize("purpose", ["dev", "business"])
def test_the_live_listener_does_not_take_a_story_for_a_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, purpose: str
) -> None:
    kinds: list[str] = []

    def fake_start(listener: Listener) -> tuple[threading.Thread, threading.Event]:
        kinds.extend(listener.kinds)
        thread = threading.Thread(target=lambda: None)
        thread.start()
        return thread, threading.Event()

    monkeypatch.setattr("kaiku.cli.start_listener", fake_start)
    monkeypatch.setattr("kaiku.cli._open_sheet_for", lambda settings, *, dry_run: None)
    monkeypatch.setattr("kaiku.cli.drive_uploader", lambda settings: None)

    join_with_nobody(tmp_path, monkeypatch, ["--purpose", purpose], "live")

    assert "issue" in kinds
    assert not {"story-start", "story-stop"} & set(kinds)


def test_process_fails_and_says_why_when_a_story_is_not_good(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi Kaiku stop user story")
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    write_stories_as_claude(monkeypatch, "# A story")

    assert main(["process", str(tmp_path)]) == 1
    assert '"## Who was speaking" is missing' in capsys.readouterr().err


def test_check_stories_says_they_are_good(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi Kaiku stop user story")
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    write_stories_as_claude(monkeypatch)
    main(["process", str(tmp_path)])
    capsys.readouterr()

    assert main(["check", str(tmp_path), "--stories"]) == 0
    assert capsys.readouterr().out == "The user story is good.\n"


def test_check_stories_cannot_be_mixed_with_the_business_check(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["check", str(tmp_path), "--stories", "--business"])


def test_check_can_check_one_story_written_during_the_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "live").mkdir()
    live = {"stories": [{"number": 2}], "ignored": []}
    (tmp_path / "live" / "stories.json").write_text(json.dumps(live), encoding="utf-8")
    story_folder(tmp_path, {2: GOOD})

    assert main(["check", str(tmp_path), "--stories", "--live", "2"]) == 0
    assert capsys.readouterr().out == "User story 2 is good.\n"

    assert main(["check", str(tmp_path), "--stories", "--live", "3"]) == 1
    assert "has no user story 3" in capsys.readouterr().err


def test_a_second_run_keeps_a_story_it_does_not_find_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi Kaiku stop user story")
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    write_stories_as_claude(monkeypatch)
    main(["process", str(tmp_path)])
    story_meeting(tmp_path, monkeypatch, "nothing was heard this time")
    capsys.readouterr()

    assert main(["process", str(tmp_path)]) == 0

    assert "Kept 1 found earlier, but not this time." in capsys.readouterr().out
    written = json.loads((tmp_path / "stories.json").read_text(encoding="utf-8"))
    assert [(s["number"], s["lines"][0]["text"]) for s in written["stories"]] == [(1, "hi")]


ISSUE_THEN_STORY = "Kaiku issue blue Kaiku start user story build secret Kaiku stop user story"
# The same words, with the start misheard. "secret" is still at 8 seconds.
START_MISHEARD = "Kaiku issue blue Cake who start user story secret Kaiku stop user story"


def issue_lines(folder: Path) -> str:
    entries = json.loads((folder / "triggers.json").read_text(encoding="utf-8"))
    (issue,) = [entry for entry in entries if entry["kind"] == "issue"]

    return " ".join(line["text"] for line in issue["lines"])


def stand_in_for_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the issue and story handovers, which these tests do not need."""
    monkeypatch.setattr("kaiku.cli._hand_over_issues", lambda *args, **kwargs: None)
    monkeypatch.setattr("kaiku.cli._hand_over_stories", lambda *args: None)
    monkeypatch.setattr("kaiku.cli._start_builds", lambda *args, **kwargs: None)


def test_an_issue_never_runs_into_a_story_an_earlier_run_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    stand_in_for_claude(monkeypatch)
    story_meeting(tmp_path, monkeypatch, ISSUE_THEN_STORY)
    assert main(["process", str(tmp_path), "--dry-run"]) == 0
    assert issue_lines(tmp_path) == "Kaiku issue blue"

    story_meeting(tmp_path, monkeypatch, START_MISHEARD)
    for _ in range(2):  # and again, once the misheard run is the one before
        assert main(["process", str(tmp_path), "--dry-run"]) == 0
        assert "secret" not in issue_lines(tmp_path)


def test_an_issue_never_runs_into_a_story_that_a_later_one_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    stand_in_for_claude(monkeypatch)
    again = " Kaiku start user story build more Kaiku stop user story"
    first = "Kaiku issue blue Kaiku start user story build secret one two" + again
    story_meeting(tmp_path, monkeypatch, first)
    assert main(["process", str(tmp_path), "--dry-run"]) == 0

    missed = "Kaiku issue blue Cake who start user story secret one two" + again
    story_meeting(tmp_path, monkeypatch, missed)
    for _ in range(2):
        assert main(["process", str(tmp_path), "--dry-run"]) == 0
        assert "secret" not in issue_lines(tmp_path)


def test_an_issue_never_runs_into_a_story_start_heard_only_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    stand_in_for_claude(monkeypatch)
    story_meeting(tmp_path, monkeypatch, START_MISHEARD)
    remember_marks(tmp_path, [3.0])

    assert main(["process", str(tmp_path), "--dry-run"]) == 0

    assert issue_lines(tmp_path) == "Kaiku issue blue"


def test_frame_says_where_the_picture_is_and_its_size(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = recorded(tmp_path / "recordings")
    monkeypatch.setattr("kaiku.cli.RECORDINGS", tmp_path / "recordings")

    assert main(["frame", str(folder), "1", "2.5"]) == 0

    saved = folder / "story-frames" / "1-1.png"
    assert capsys.readouterr().out == f"{saved} (320 by 240 pixels)\n"


def test_frame_says_when_no_screen_was_shared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)
    monkeypatch.setattr("kaiku.cli.RECORDINGS", tmp_path / "recordings")

    assert main(["frame", str(folder), "1", "2.5"]) == 0
    assert "No screen was being shared at 2.5s" in capsys.readouterr().out


def test_frame_refuses_a_folder_outside_recordings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)

    assert main(["frame", str(folder), "1", "2.5"]) == 1
    assert "is not a meeting folder" in capsys.readouterr().err


def builds_in(folder: Path) -> list[tuple[int, str | None, str]]:
    found = json.loads((folder / "builds.json").read_text(encoding="utf-8"))["builds"]

    return [(build["story"], build["repository"], build["state"]) for build in found]


def test_process_records_where_each_story_is_built_or_why_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    said = "Kaiku start user story build in Turva one Kaiku stop user story "
    said += "Kaiku start user story build in clinic two Kaiku stop user story"
    story_meeting(tmp_path, monkeypatch, said)
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    prompts = write_stories_as_claude(monkeypatch)

    assert main(["process", str(tmp_path), "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert len(prompts) == 1
    assert builds_in(tmp_path) == [(1, "turva", "accepted"), (2, None, "refused")]
    assert "User story 1 is to be built in turva." in out
    assert "2 will not be built: the repository named was not recognised." in out
    assert (tmp_path / "stories" / "2.md").is_file()


def test_process_hears_a_listed_mishearing_and_a_second_run_keeps_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repos = tmp_path / "repos.json"
    entry = {"name": "other-app", "checkout": "/made/up", "heard": ["udder"]}
    repos.write_text(json.dumps([entry]), encoding="utf-8")
    monkeypatch.setenv("KAIKU_BUILD_REPOS", str(repos))
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    write_stories_as_claude(monkeypatch)
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build in udder hi")
    assert main(["process", str(tmp_path), "--dry-run"]) == 0
    assert builds_in(tmp_path) == [(1, "other-app", "accepted")]

    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi")
    assert main(["process", str(tmp_path), "--dry-run"]) == 0
    assert builds_in(tmp_path) == [(1, "other-app", "accepted")]


def test_no_build_is_recorded_for_stories_that_fail_their_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "Kaiku start user story build hi")
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    write_stories_as_claude(monkeypatch, "# A story")

    assert main(["process", str(tmp_path)]) == 1
    assert not (tmp_path / "builds.json").exists()


def test_a_bad_repositories_file_stops_process_before_the_slow_work(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    story_meeting(tmp_path, monkeypatch, "hi")
    monkeypatch.setenv("KAIKU_BUILD_REPOS", str(tmp_path / "gone.json"))

    assert main(["process", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "gone.json could not be read" in captured.err
    assert "Transcribed" not in captured.out


def test_check_build_gives_the_file_and_line_and_never_the_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record = made_up_build(tmp_path)
    people = tmp_path / "people.json"
    people.write_text(json.dumps(PEOPLE), encoding="utf-8")
    monkeypatch.setenv("KAIKU_PEOPLE", str(people))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    write_record(tmp_path / "state" / "kaiku" / "builds", asdict(record))
    monkeypatch.chdir("/")

    put(record, "page.txt", "one\n")
    put(record, "new.txt", "clean\n")
    assert main(["check-build", record.id]) == 0
    assert "in 1 changed file. It cannot find what it does not know" in capsys.readouterr().out

    put(record, "new.txt", "clean\nLarkspur\n")
    assert main(["check-build", record.id]) == 1
    out = capsys.readouterr().out
    assert "Found 1 possible private detail in 1 changed file:\n  new.txt:2\n" in out
    assert "larkspur" not in out.lower()

    assert main(["check-build", "unknown"]) == 1
    assert "The record of build unknown could not be read." in capsys.readouterr().err

    people.write_text("{", encoding="utf-8")
    assert main(["check-build", record.id]) == 1
    assert "not valid JSON" in capsys.readouterr().err


def ready_meeting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Scripts]:
    """A meeting directly inside recordings/, with stand-ins for Claude and every script."""
    folder = tmp_path / "recordings" / "2026-12-04-1400"
    folder.mkdir(parents=True)
    story_meeting(folder, monkeypatch, "Kaiku start user story build hi")
    write_stories_as_claude(monkeypatch)
    scripts = Scripts(tmp_path, monkeypatch)
    checkout = tmp_path / "turva"
    checkout.mkdir()
    monkeypatch.setenv("KAIKU_TURVA_PATH", str(checkout))
    monkeypatch.setenv("KAIKU_BUILDERS", "Ana")
    monkeypatch.setattr("kaiku.cli.RECORDINGS", tmp_path / "recordings")
    monkeypatch.setattr("kaiku.build.Tools", lambda: scripts.tools)

    return folder, scripts


def test_process_starts_each_build_once_and_never_in_a_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, scripts = ready_meeting(tmp_path, monkeypatch)

    assert main(["process", str(folder), "--dry-run"]) == 0
    assert scripts.ran == []
    assert "This is a dry run, so no build was started." in capsys.readouterr().out

    assert main(["process", str(folder)]) == 0
    assert "User story 1 is being built in turva-2, as build " in capsys.readouterr().out
    assert main(["process", str(folder)]) == 0
    assert scripts.ran == ["free", "start"]


def test_a_failed_build_does_not_fail_the_meeting_and_can_be_started_by_hand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, scripts = ready_meeting(tmp_path, monkeypatch)
    scripts.start = ("waiting", "somebody is needed")

    assert main(["process", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "User story 1 is waiting in turva-2: somebody is needed." in out
    assert f"To try again: kaiku build {folder} 1" in out

    assert main(["build", str(folder), "1"]) == 1
    scripts.start = ("started", "")
    assert main(["build", str(folder), "1"]) == 0
    assert "is being built in turva-2" in capsys.readouterr().out

    assert main(["build", str(folder), "1"]) == 1
    assert "has already started, or may have" in capsys.readouterr().err


def test_the_clean_up_says_how_many_build_records_it_deleted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    scripts = Scripts(tmp_path, monkeypatch)
    monkeypatch.setattr("kaiku.build.Tools", lambda: scripts.tools)
    write_record(builds_root(), {**asdict(RECORD), "date": "2020-01-01T09:00:00+00:00"})

    assert main(["clean", "--recordings", str(tmp_path / "none")]) == 0

    assert "Deleted 1 old build record." in capsys.readouterr().out
    assert list(builds_root().iterdir()) == []
