"""Tests for kaiku.publish, with a stand-in for gh."""

import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from kaiku.detect.check import TEXT_FIELDS
from kaiku.meeting import Meeting, Participant, Screen
from kaiku.publish import (
    LABEL,
    PublishError,
    check_gh_token,
    checked_gh_runner,
    gh_runner,
    publish,
    render_body,
)

START = datetime(2026, 12, 4, 14, 0, 0, tzinfo=UTC)


def request(number: int) -> dict[str, Any]:
    data: dict[str, Any] = {field: f"the {field}" for field in TEXT_FIELDS}
    data.update(
        number=number,
        title=f"Make button {number} blue",
        raised_by="Ana",
        file="frontend/src/Button.tsx",
        component="Button",
        at=75.0,
        ends_at=90.0,
        transcript=[
            {"speaker": "Ana", "at": 75.0, "text": "Kaiku issue, make it blue"},
            {"speaker": "Bo", "at": 80.0, "text": "Agreed"},
        ],
    )

    return data


def meeting(folder: Path, requests: int = 1, *, screen: bool = True) -> Meeting:
    (folder / "frames").mkdir()
    (folder / "requests").mkdir()
    triggers = []
    for n in range(1, requests + 1):
        (folder / "requests" / f"{n}.json").write_text(json.dumps(request(n)), encoding="utf-8")
        if screen:
            (folder / "frames" / f"{n}.png").write_bytes(b"png")
        triggers.append({"number": n, "frame": f"frames/{n}.png" if screen else None})
    (folder / "triggers.json").write_text(json.dumps(triggers), encoding="utf-8")

    ana = Participant("Ana", folder / "ana.webm", START)
    shared = Screen(folder / "screen.webm", START) if screen else None

    return Meeting(folder=folder, date=date(2026, 12, 4), participants=(ana,), screen=shared)


class FakeGh:
    def __init__(self, fail: str | None = None) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail
        self.next_issue = 41

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(command))
        if self.fail and self.fail in command:
            return subprocess.CompletedProcess(command, 1, "", "HTTP 403")
        if "create" in command:
            self.next_issue += 1
            url = f"https://github.com/example/turva/issues/{self.next_issue}\n"
            return subprocess.CompletedProcess(command, 0, url, "")

        return subprocess.CompletedProcess(command, 0, "", "")


def test_the_body_holds_each_part(tmp_path: Path) -> None:
    body = render_body(meeting(tmp_path), request(1))

    assert body.startswith("the summary")
    assert "`frontend/src/Button.tsx` (Button)" in body
    assert "**Page:** the page" in body
    assert "**Element:** the element" in body
    assert "**Raised by:** Ana, 04 December 2026 at 14:01:15" in body
    assert "<details>" in body
    assert "**Ana** (75s): Kaiku issue, make it blue" in body
    assert "**Bo** (80s): Agreed" in body


def test_the_time_is_uk_clock_time_in_summer(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    summer = Participant("Ana", tmp_path / "ana.webm", datetime(2026, 7, 3, 13, 0, tzinfo=UTC))
    the_meeting = Meeting(
        tmp_path, date(2026, 7, 3), (summer,), Screen(tmp_path / "s", summer.started_at)
    )

    assert "at 14:01:15" in render_body(the_meeting, request(1))


def test_an_issue_is_opened_with_the_label_then_the_screenshot_attached(tmp_path: Path) -> None:
    gh = FakeGh()

    done = publish(meeting(tmp_path), "example/turva", dry_run=False, run=gh)

    create, edit = gh.calls
    assert create[:3] == ["gh", "issue", "create"]
    assert create[create.index("--label") + 1] == LABEL
    assert create[create.index("--repo") + 1] == "example/turva"
    assert create[create.index("--title") + 1] == "Make button 1 blue"
    assert edit[:4] == ["gh", "issue", "edit", "42"]
    assert edit[edit.index("--attach") + 1].startswith(str(tmp_path / "frames" / "1.png") + "#")
    assert done == ["https://github.com/example/turva/issues/42"]


def test_the_issue_number_is_saved_and_a_second_run_skips_it(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    publish(the_meeting, "example/turva", dry_run=False, run=FakeGh())
    saved = json.loads((tmp_path / "requests" / "1.json").read_text(encoding="utf-8"))
    gh = FakeGh()

    publish(the_meeting, "example/turva", dry_run=False, run=gh)

    assert saved["issue"] == 42
    assert gh.calls == []


def test_a_dry_run_writes_drafts_and_calls_no_gh(tmp_path: Path) -> None:
    gh = FakeGh()

    done = publish(meeting(tmp_path, requests=2), "example/turva", dry_run=True, run=gh)

    assert gh.calls == []
    assert done == [str(tmp_path / "issues" / "1.md"), str(tmp_path / "issues" / "2.md")]
    assert (
        (tmp_path / "issues" / "2.md")
        .read_text(encoding="utf-8")
        .startswith("# Make button 2 blue")
    )


def add_crop(folder: Path, number: int) -> None:
    path = folder / "requests" / f"{number}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["crop"] = {"x": 0, "y": 0, "width": 480, "height": 320}
    path.write_text(json.dumps(data), encoding="utf-8")
    (folder / "frames" / f"{number}-crop.png").write_bytes(b"png")


def test_a_request_with_a_crop_attaches_the_crop_with_its_caption(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    add_crop(tmp_path, 1)
    gh = FakeGh()

    publish(the_meeting, "example/turva", dry_run=False, run=gh)

    attach = gh.calls[1][gh.calls[1].index("--attach") + 1]
    crop = str(tmp_path / "frames" / "1-crop.png")
    assert attach == f"{crop}#The shared screen when the request was made, zoomed in on the element"


def test_a_request_said_with_no_screen_shared_has_no_screenshot(tmp_path: Path) -> None:
    gh = FakeGh()

    done = publish(meeting(tmp_path, screen=False), "example/turva", dry_run=False, run=gh)

    (create,) = gh.calls
    assert create[:3] == ["gh", "issue", "create"]
    assert "screenshot" not in create[create.index("--body") + 1]
    assert done == ["https://github.com/example/turva/issues/42"]


def test_a_dry_run_links_the_crop_or_no_picture(tmp_path: Path) -> None:
    with_crop = tmp_path / "with"
    without = tmp_path / "without"
    with_crop.mkdir()
    without.mkdir()
    first = meeting(with_crop)
    add_crop(with_crop, 1)

    publish(first, "example/turva", dry_run=True, run=FakeGh())
    publish(meeting(without, screen=False), "example/turva", dry_run=True, run=FakeGh())

    draft = (with_crop / "issues" / "1.md").read_text(encoding="utf-8")
    assert f"]({with_crop / 'frames' / '1-crop.png'})" in draft
    assert "![" not in (without / "issues" / "1.md").read_text(encoding="utf-8")


def test_a_failed_create_is_reported(tmp_path: Path) -> None:
    with pytest.raises(PublishError, match="request 1: gh issue create failed: HTTP 403"):
        publish(meeting(tmp_path), "example/turva", dry_run=False, run=FakeGh(fail="create"))


IMAGE = '<img width="480" alt="The shared screen" src="https://github.com/user-attachments/1" />'


class FakeGhWithBody(FakeGh):
    """Answers gh issue view with a body holding an attached picture."""

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        if "view" in command:
            self.calls.append(list(command))
            return subprocess.CompletedProcess(command, 0, f"Old body\n\n{IMAGE}\n", "")

        return super().__call__(command)


def change(folder: Path, number: int, **values: Any) -> None:
    path = folder / "requests" / f"{number}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(values)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_an_opened_issue_keeps_a_hash_of_what_was_published(tmp_path: Path) -> None:
    publish(meeting(tmp_path), "example/turva", dry_run=False, run=FakeGh())

    saved = json.loads((tmp_path / "requests" / "1.json").read_text(encoding="utf-8"))
    assert len(saved["published_hash"]) == 64


def test_an_edited_request_is_republished_once_keeping_its_picture(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    publish(the_meeting, "example/turva", dry_run=False, run=FakeGh())
    change(tmp_path, 1, summary="Ana asked for it to be blue, and Bo for a border.")
    gh = FakeGhWithBody()

    first = publish(the_meeting, "example/turva", dry_run=False, run=gh)
    second = publish(the_meeting, "example/turva", dry_run=False, run=gh)

    view, edit = gh.calls
    assert view[:4] == ["gh", "issue", "view", "42"]
    assert edit[:4] == ["gh", "issue", "edit", "42"]
    body = edit[edit.index("--body") + 1]
    assert body.startswith("Ana asked for it to be blue, and Bo for a border.")
    assert "updated this issue after the meeting" in body
    assert body.rstrip().endswith(IMAGE)
    assert edit[edit.index("--title") + 1] == "Make button 1 blue"
    assert first == ["https://github.com/example/turva/issues/42"]
    assert second == []


def test_an_unchanged_published_request_is_not_touched(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    publish(the_meeting, "example/turva", dry_run=False, run=FakeGh())
    gh = FakeGhWithBody()

    assert publish(the_meeting, "example/turva", dry_run=False, run=gh) == []
    assert gh.calls == []


def test_a_request_published_before_hashes_were_kept_is_left_alone(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    change(tmp_path, 1, issue=7, issue_url="https://github.com/example/turva/issues/7")
    gh = FakeGhWithBody()

    assert publish(the_meeting, "example/turva", dry_run=False, run=gh) == []
    assert gh.calls == []


def test_a_request_with_no_issue_is_opened_not_updated(tmp_path: Path) -> None:
    gh = FakeGhWithBody()

    publish(meeting(tmp_path), "example/turva", dry_run=False, run=gh)

    assert [call[2] for call in gh.calls] == ["create", "edit"]
    assert "--attach" in gh.calls[1]


def test_a_failed_edit_is_reported(tmp_path: Path) -> None:
    the_meeting = meeting(tmp_path)
    publish(the_meeting, "example/turva", dry_run=False, run=FakeGh())
    change(tmp_path, 1, summary="Something new")

    class FailingEdit(FakeGhWithBody):
        def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
            if "edit" in command:
                return subprocess.CompletedProcess(command, 1, "", "HTTP 404")
            return super().__call__(command)

    with pytest.raises(PublishError, match="issue 42: gh issue edit failed: HTTP 404"):
        publish(the_meeting, "example/turva", dry_run=False, run=FailingEdit())


def test_the_token_reaches_gh_as_gh_token(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}

    def fake_run(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.update(kwargs["env"])
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("GH_TOKEN", "the-other-token")
    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)

    gh_runner("made-up-token")(["gh", "issue", "list"])

    assert seen["GH_TOKEN"] == "made-up-token"


def test_without_a_token_gh_keeps_its_own_sign_in(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, Any]] = []

    def fake_run(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append(kwargs)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)

    gh_runner("")(["gh", "issue", "list"])

    assert "env" not in seen[0]


def test_a_refused_issue_does_not_show_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "HTTP 403")

    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)

    with pytest.raises(PublishError) as raised:
        publish(meeting(tmp_path), "example/turva", dry_run=False, run=gh_runner("made-up-token"))

    assert "made-up-token" not in str(raised.value)


def fake_gh(folder: Path, prints: str) -> Path:
    """A stand-in for gh whose `gh auth token` prints this, as a wrapper or the real gh would."""
    script = folder / "gh"
    script.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "{prints}"\n', encoding="utf-8")
    script.chmod(0o755)

    return script


def test_gh_calls_go_to_the_gh_named(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []

    def fake_run(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        commands.append(list(command))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("kaiku.publish.subprocess.run", fake_run)

    gh_runner("made-up-token", "/opt/real/gh")(["gh", "issue", "list"])
    gh_runner("", "/opt/real/gh")(["gh", "issue", "list"])

    assert commands == [["/opt/real/gh", "issue", "list"]] * 2


def test_a_gh_that_uses_the_token_passes_the_check(tmp_path: Path) -> None:
    gh = str(fake_gh(tmp_path, "$GH_TOKEN"))

    checked_gh_runner("made-up-token", gh)


def test_a_gh_that_swaps_the_token_is_refused_without_showing_either(tmp_path: Path) -> None:
    gh = str(fake_gh(tmp_path, "the-wrappers-token"))

    with pytest.raises(PublishError, match="does not use KAIKU_GITHUB_TOKEN") as raised:
        checked_gh_runner("made-up-token", gh)

    assert "made-up-token" not in str(raised.value)
    assert "the-wrappers-token" not in str(raised.value)
    assert "KAIKU_GH" in str(raised.value)


def test_a_gh_that_cannot_be_run_is_named(tmp_path: Path) -> None:
    gh = str(tmp_path / "no-such-gh")

    with pytest.raises(PublishError, match="no-such-gh cannot be run"):
        checked_gh_runner("made-up-token", gh)


def test_without_a_token_gh_is_not_asked_for_one() -> None:
    def never(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        raise AssertionError("gh was run")

    check_gh_token(never, "", "gh")
