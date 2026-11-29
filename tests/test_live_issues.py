"""Tests for kaiku.live.issues, with stand-ins for Claude's session and for gh."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from kaiku.detect.check import TEXT_FIELDS, CheckError, check_live_request
from kaiku.handover import HandoverError, prompt_for_live_story, prompt_for_request
from kaiku.live.issues import LiveIssues
from kaiku.meeting import Meeting
from kaiku.publish import PublishError, Runner
from kaiku.settings import DEFAULTS, Settings, load_settings
from kaiku.sheet import COLUMNS, Sheet
from tests.test_sheet import FakeWorksheet
from tests.test_stories import GOOD


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def settings(tmp_path: Path) -> Settings:
    return load_settings(tmp_path / ".env")


def request(number: int) -> dict[str, Any]:
    data: dict[str, Any] = {field: f"the {field}" for field in TEXT_FIELDS}
    data.update(
        number=number,
        at=10.0,
        ends_at=20.0,
        transcript=[{"speaker": "Ana", "at": 10.0, "text": "Kaiku issue, make it blue"}],
        crop=None,
    )

    return data


def meeting_folder(folder: Path, numbers: list[int]) -> Path:
    (folder / "ana.webm").write_bytes(b"audio")
    manifest = {
        "date": "2026-12-04",
        "participants": [
            {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:00Z"}
        ],
    }
    (folder / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "live").mkdir()
    entries = [{"number": n, "frame": None, "frame_size": None} for n in numbers]
    (folder / "live" / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")

    return folder


class FakeClaude:
    """Writes the request a prompt names, unless told to fail on it."""

    def __init__(self, folder: Path, fail_on: int | None = None) -> None:
        self.folder = folder
        self.fail_on = fail_on
        self.prompts: list[str] = []

    def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
        assert prompt is not None
        self.prompts.append(prompt)
        number = int(prompt.split("for request ")[1].split()[0])
        if number == self.fail_on:
            raise HandoverError("the kaiku session was busy for an hour")

        (folder / "requests").mkdir(exist_ok=True)
        path = folder / "requests" / f"{number}.json"
        path.write_text(json.dumps(request(number)), encoding="utf-8")


def test_the_prompt_names_the_live_section_and_the_request(tmp_path: Path) -> None:
    prompt = prompt_for_request(tmp_path, Path("/turva"), 3)

    assert '"One request, during the meeting"' in prompt
    assert "for request 3 " in prompt
    assert "/turva" in prompt


def test_requests_are_handed_over_and_opened_one_at_a_time_in_order(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, [1, 2])
    claude = FakeClaude(folder)
    published: list[int] = []

    def publish(
        meeting: Meeting,
        entry: dict[str, Any],
        repo: str,
        *,
        dry_run: bool,
        run: Runner | None = None,
    ) -> str:
        published.append(entry["number"])
        return f"https://github.com/example/turva/issues/{40 + entry['number']}"

    said: list[str] = []
    issues = LiveIssues(
        folder, settings(tmp_path), dry_run=False, handover=claude, publish=publish, say=said.append
    )
    thread = issues.start()
    issues.submit({"number": 1, "frame": None})
    issues.submit({"number": 2, "frame": None})
    issues.finish(thread)

    assert published == [1, 2]
    assert ["for request 1 " in claude.prompts[0], "for request 2 " in claude.prompts[1]] == [
        True,
        True,
    ]
    assert said == [
        "Live: Opened request 1: https://github.com/example/turva/issues/41",
        "Live: Opened request 2: https://github.com/example/turva/issues/42",
    ]


def test_a_failed_handover_is_said_and_left_for_the_final_pass(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, [1, 2])
    published: list[int] = []

    def publish(
        meeting: Meeting,
        entry: dict[str, Any],
        repo: str,
        *,
        dry_run: bool,
        run: Runner | None = None,
    ) -> str:
        published.append(entry["number"])
        return "drafted"

    said: list[str] = []
    issues = LiveIssues(
        folder,
        settings(tmp_path),
        dry_run=True,
        handover=FakeClaude(folder, fail_on=1),
        publish=publish,
        say=said.append,
    )
    thread = issues.start()
    issues.submit({"number": 1, "frame": None})
    issues.submit({"number": 2, "frame": None})
    issues.finish(thread)

    assert published == [2]
    assert said[0].startswith("Live: request 1 was not opened, so the final pass will:")
    assert said[1] == "Live: Drafted request 2: drafted"


def test_a_live_request_is_checked_against_the_live_triggers(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, [1])
    (folder / "requests").mkdir()
    (folder / "requests" / "1.json").write_text(json.dumps(request(1)), encoding="utf-8")

    assert check_live_request(folder, 1)["number"] == 1


def test_a_request_not_in_the_live_triggers_is_refused(tmp_path: Path) -> None:
    folder = meeting_folder(tmp_path, [1])

    with pytest.raises(CheckError, match="live/triggers.json has no request 2"):
        check_live_request(folder, 2)


def test_a_live_action_is_handed_over_with_the_business_prompt_and_added(
    tmp_path: Path,
) -> None:
    folder = meeting_folder(tmp_path, [])
    entries = [{"number": 1, "kind": "action", "frame": None, "frame_size": None}]
    (folder / "live" / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")
    (folder / "actions-open.json").write_text("[]", encoding="utf-8")
    worksheet = FakeWorksheet([list(COLUMNS)])
    prompts: list[str] = []

    class WritesAnAction:
        def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
            assert prompt is not None
            prompts.append(prompt)
            (folder / "actions").mkdir(exist_ok=True)
            action = {
                "number": 1,
                "action": "Call the bank",
                "owner": "Bo",
                "due": "",
                "raised_by": "Ana",
                "at": 3.0,
                "crop": None,
                "transcript": [{"speaker": "Ana", "at": 3.0, "text": "Kaiku action"}],
            }
            (folder / "actions" / "1.json").write_text(json.dumps(action), encoding="utf-8")

    said: list[str] = []
    issues = LiveIssues(
        folder,
        settings(tmp_path),
        dry_run=False,
        handover=WritesAnAction(),
        say=said.append,
        sheet=Sheet(worksheet),
    )
    thread = issues.start()
    issues.submit(entries[0])
    issues.finish(thread)

    assert '"One action, during the meeting"' in prompts[0]
    assert "procedure-business.md" in prompts[0]
    assert worksheet.rows[1][:3] == ["1", "Call the bank", "Bo"]
    assert said == ["Live: Wrote to the sheet for trigger 1: - **Added 1:** Call the bank, for Bo."]


def test_a_live_issue_is_opened_with_the_github_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = meeting_folder(tmp_path, [1])
    (tmp_path / ".env").write_text("KAIKU_GITHUB_TOKEN=made-up-token\n", encoding="utf-8")
    tokens: list[str] = []

    def fake_run(command: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        tokens.append(kwargs["env"]["GH_TOKEN"])
        # The real gh prints the token it was given.
        return subprocess.CompletedProcess(command, 0, kwargs["env"]["GH_TOKEN"], "")

    def publish(
        meeting: Meeting, entry: dict[str, Any], repo: str, *, dry_run: bool, run: Runner
    ) -> str:
        run(["gh", "issue", "create"])
        return "opened"

    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)
    issues = LiveIssues(
        folder, settings(tmp_path), dry_run=False, handover=FakeClaude(folder), publish=publish
    )

    assert issues.handle({"number": 1, "frame": None}) == "opened"
    assert tokens == ["made-up-token", "made-up-token"]


def test_a_live_issue_is_not_opened_when_gh_swaps_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = meeting_folder(tmp_path, [1])
    (tmp_path / ".env").write_text("KAIKU_GITHUB_TOKEN=made-up-token\n", encoding="utf-8")
    opened: list[str] = []

    def fake_run(command: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, "the-wrappers-token", "")

    def publish(
        meeting: Meeting, entry: dict[str, Any], repo: str, *, dry_run: bool, run: Runner
    ) -> str:
        opened.append(repo)
        return "opened"

    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)
    issues = LiveIssues(
        folder, settings(tmp_path), dry_run=False, handover=FakeClaude(folder), publish=publish
    )

    with pytest.raises(PublishError, match="does not use KAIKU_GITHUB_TOKEN"):
        issues.handle({"number": 1, "frame": None})

    assert opened == []


class WritesAStory:
    """Stands in for Claude, writing the text given as story 1."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str | None] = []

    def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
        self.prompts.append(prompt)
        (folder / "stories").mkdir(exist_ok=True)
        (folder / "stories" / "1.md").write_text(self.text, encoding="utf-8")


def handle_a_story(folder: Path, claude: WritesAStory) -> list[str]:
    """Put story 1 through the live queue, with publishing forbidden, and return what it said."""
    meeting_folder(folder, [])
    live = {"stories": [{"number": 1}], "ignored": []}
    (folder / "live" / "stories.json").write_text(json.dumps(live), encoding="utf-8")

    def publish(*args: object, **kwargs: object) -> str:
        raise AssertionError("a story must never be published")

    said: list[str] = []
    issues = LiveIssues(
        folder, settings(folder), dry_run=False, handover=claude, publish=publish, say=said.append
    )
    thread = issues.start()
    issues.submit({"number": 1, "kind": "story"})
    issues.finish(thread)

    return said


def test_a_live_story_is_written_and_never_published(tmp_path: Path) -> None:
    claude = WritesAStory(GOOD)

    assert handle_a_story(tmp_path, claude) == ["Live: Wrote user story 1: stories/1.md"]
    assert claude.prompts == [prompt_for_live_story(tmp_path, 1)]


def test_a_live_story_that_is_not_good_is_left_for_the_final_pass(tmp_path: Path) -> None:
    (said,) = handle_a_story(tmp_path, WritesAStory("not a story"))

    assert said.startswith("Live: user story 1 was not written, so the final pass will:")
