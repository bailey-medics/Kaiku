"""Tests for kaiku.build. Every script is a stand-in, so no real worktree is touched."""

import json
import os
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from kaiku import build as building
from kaiku.build import (
    SENDING,
    UNSURE,
    Tools,
    builds_lock,
    clean_builds,
    run_script,
    script_environment,
    send_banner,
    start_builds,
    start_one,
)
from kaiku.builds import Build, BuildError, builds_root, read_builds, read_record, write_builds
from kaiku.settings import Settings, load_settings
from kaiku.stories import HEADINGS
from tests.test_builds import RECORD, write_record

STORY = "# A made-up secret\n\n" + "\n\n".join(f"## {heading}\n\nWords." for heading in HEADINGS)


class Crash(BaseException):
    """Stands in for Kaiku being killed, so nothing in it can catch this."""


class Scripts:
    """Stands in for the worktree scripts, and keeps the reservations they would."""

    def __init__(self, home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.home = home
        self.ran: list[str] = []
        self.commands: list[list[str]] = []
        self.banners: list[str] = []
        self.held: list[str] = []
        self.free: list[str] = ["turva-2", "turva-3"]
        self.start: tuple[str, str] = ("started", "")
        self.codes: dict[str, int] = {}
        self.prints: dict[str, str] = {}
        self.before: Callable[[str], None] = lambda name: None
        self.tools = Tools(run=self.run, banner=self.banners.append)

        folder = home / "scripts"
        folder.mkdir(exist_ok=True)
        for name in ("WORKTREES", "NEW_WORKTREE", "START_BUILD"):
            (folder / name).touch()
            monkeypatch.setattr(building, name, folder / name)

    def reserved(self, worktree: str) -> str:
        self.held.append(f"reservation-{len(self.held) + 1}")

        return json.dumps({"worktree": str(self.home / worktree), "reservation": self.held[-1]})

    def run(self, command: Sequence[str], seconds: float) -> "subprocess.CompletedProcess[str]":
        script = Path(command[0]).name
        name = {"NEW_WORKTREE": "new", "START_BUILD": "start"}.get(script, command[1])
        self.ran.append(name)
        self.commands.append(list(command))
        self.before(name)
        code, text = 0, ""

        if name == "free":
            code, text = (0, self.reserved(self.free.pop(0))) if self.free else (3, "")
        elif name == "new":
            text = self.reserved("turva-9")
        elif name == "list":
            text = "".join(f"{self.home}/turva-2  {id}  since now\n" for id in self.held)
        elif name == "start":
            state, reason = self.start
            code = building.START_CODES[state]
            text = json.dumps({"state": state, "reason": reason})

        return subprocess.CompletedProcess(
            command, self.codes.get(name, code), self.prints.get(name, text), ""
        )


class Room:
    """A made-up meeting with stories, ready for its builds."""

    def __init__(self, home: Path, monkeypatch: pytest.MonkeyPatch, stories: int = 1) -> None:
        self.home = home.resolve()
        self.recordings = self.home / "recordings"
        self.folder = self.recordings / "2026-12-04-1400"
        (self.folder / "stories").mkdir(parents=True)
        (self.folder / "meeting.json").write_text("{}", encoding="utf-8")
        self.checkout = self.home / "turva"
        self.checkout.mkdir()
        self.scripts = Scripts(self.home, monkeypatch)
        self.builders = "Ana"
        self.approved = {"turva": self.checkout}
        entries: list[dict[str, Any]] = [
            {"number": n, "started_by": "Ana", "repository": "turva", "at": n * 60.0}
            for n in range(1, stories + 1)
        ]
        self.tell(entries)
        for entry in entries:
            path = self.folder / "stories" / f"{entry['number']}.md"
            path.write_text(STORY, encoding="utf-8")

    def tell(self, entries: list[dict[str, Any]]) -> None:
        text = json.dumps({"stories": entries})
        (self.folder / "stories.json").write_text(text, encoding="utf-8")

    @property
    def settings(self) -> Settings:
        env = self.home / ".env"
        env.write_text(f"KAIKU_BUILDERS={self.builders}\n", encoding="utf-8")

        return load_settings(env)

    def process(self, *, dry_run: bool = False) -> list[Build]:
        return start_builds(
            self.folder,
            self.recordings,
            self.settings,
            self.approved,
            dry_run=dry_run,
            tools=self.scripts.tools,
        )

    def by_hand(self, number: int = 1, folder: Path | None = None) -> Build:
        return start_one(
            folder or self.folder,
            number,
            self.recordings,
            self.settings,
            self.approved,
            self.scripts.tools,
        )

    def saved(self, number: int = 1) -> Build:
        return next(build for build in read_builds(self.folder) if build.story == number)


@pytest.fixture
def room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Room:
    monkeypatch.delenv("KAIKU_BUILDERS", raising=False)

    return Room(tmp_path, monkeypatch)


def test_a_build_goes_to_a_free_worktree_with_only_its_id_and_paths(room: Room) -> None:
    (build,) = room.process()

    assert (build.state, build.reason) == ("started", "")
    assert build.worktree == str(room.home / "turva-2")
    assert room.saved() == build
    assert room.scripts.ran == ["free", "start"]
    free, start = room.scripts.commands
    assert free[1:] == ["free", str(room.checkout)]
    assert start[1:] == [str(room.checkout), build.worktree, build.reservation, build.id]
    assert room.scripts.banners == []


def test_the_record_holds_paths_for_this_user_alone_and_no_story(room: Room) -> None:
    (build,) = room.process()

    record = read_record(build.id, builds_root())
    folder = builds_root() / build.id
    text = (folder / "build.json").read_text(encoding="utf-8")
    assert (record.repository, record.checkout) == ("turva", str(room.checkout))
    assert (record.worktree, record.reservation) == (build.worktree, build.reservation)
    assert record.meeting == str(room.folder)
    assert record.story == str(room.folder / "stories" / "1.md")
    assert "secret" not in text and "Ana" not in text
    assert [path.name for path in folder.iterdir()] == ["build.json"]
    assert (folder / "build.json").stat().st_mode & 0o777 == 0o600
    assert folder.stat().st_mode & 0o777 == 0o700
    assert builds_root().stat().st_mode & 0o777 == 0o700


def test_an_id_is_random_and_says_nothing_about_the_meeting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room = Room(tmp_path, monkeypatch, stories=2)

    first, second = room.process()

    assert first.id != second.id
    assert len(first.id) == 16 and first.id not in room.folder.name
    assert (first.worktree, second.worktree) == (
        str(room.home / "turva-2"),
        str(room.home / "turva-3"),
    )


def test_a_new_worktree_is_made_when_none_is_free(room: Room) -> None:
    room.scripts.free = []

    (build,) = room.process()

    assert (build.state, build.worktree) == ("started", str(room.home / "turva-9"))
    assert room.scripts.ran == ["free", "new", "start"]
    assert room.scripts.commands[1][1:] == [str(room.checkout)]


def test_one_that_cannot_be_made_fails_with_a_banner_and_stops_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room = Room(tmp_path, monkeypatch, stories=2)
    room.scripts.free = []
    room.scripts.codes["new"] = 1

    def then_one_is_free(name: str) -> None:
        if room.scripts.ran.count("free") == 2:
            room.scripts.free = ["turva-3"]

    room.scripts.before = then_one_is_free

    first, second = room.process()

    assert (first.state, second.state) == ("failed", "started")
    assert "a new one could not be made" in first.reason
    assert room.scripts.banners == ["User story 1 was not built. Kaiku's output says why."]


@pytest.mark.parametrize("text", ["", "{}", "[]", '{"worktree": "turva-2", "reservation": "a"}'])
def test_a_worktree_script_that_prints_something_else_fails(room: Room, text: str) -> None:
    room.scripts.prints["free"] = text

    assert room.process()[0].state == "failed"
    assert "start" not in room.scripts.ran


@pytest.mark.parametrize("name", ["free", "new"])
def test_a_worktree_script_that_takes_too_long_fails(room: Room, name: str) -> None:
    def slow(ran: str) -> None:
        if ran == name:
            raise subprocess.TimeoutExpired(name, 1)

    room.scripts.free = []
    room.scripts.before = slow

    (build,) = room.process()

    assert (build.state, "took too long" in build.reason) == ("failed", True)


@pytest.mark.parametrize("state", ["failed", "in-use"])
def test_a_build_that_was_not_sent_has_failed_and_keeps_its_worktree(
    room: Room, state: str
) -> None:
    room.scripts.start = (state, "the reason")

    (build,) = room.process()

    assert (build.state, build.reason) == ("failed", "the reason")
    assert build.reservation == "reservation-1"
    assert len(room.scripts.banners) == 1


def test_a_waiting_build_leaves_the_banner_to_the_script(room: Room) -> None:
    room.scripts.start = ("waiting", "the reason")

    (build,) = room.process()

    assert (build.state, build.reason) == ("waiting", "the reason")
    assert room.scripts.banners == []


def test_one_not_seen_to_start_counts_as_started_and_is_never_sent_again(room: Room) -> None:
    room.scripts.start = ("unsure", "not seen")

    (build,) = room.process()
    room.process()

    assert (build.state, build.reason) == ("started", UNSURE)
    assert room.scripts.ran == ["free", "start"]
    with pytest.raises(BuildError, match="may have"):
        room.by_hand()


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", 1),
        ("{", 0),
        ('{"state": "other", "reason": ""}', 0),
        ('{"state": "failed", "reason": ""}', 0),
        ('{"state": "started", "reason": ""}', 1),
        ('{"state": ["failed"], "reason": ""}', 1),
    ],
)
def test_an_answer_that_makes_no_sense_counts_as_started(room: Room, text: str, code: int) -> None:
    room.scripts.prints["start"] = text
    room.scripts.codes["start"] = code

    (build,) = room.process()

    assert (build.state, build.reason) == ("started", UNSURE)
    assert len(room.scripts.banners) == 1


def test_a_start_that_takes_too_long_counts_as_started(room: Room) -> None:
    def slow(name: str) -> None:
        if name == "start":
            raise subprocess.TimeoutExpired(name, 1)

    room.scripts.before = slow

    assert (room.process()[0].state, room.saved().reason) == ("started", UNSURE)


def crash_at(room: Room, step: str) -> None:
    def crash(name: str) -> None:
        if name == step:
            raise Crash

    room.scripts.before = crash
    with pytest.raises(Crash):
        room.process()
    room.scripts.before = lambda name: None


def test_a_crash_before_there_is_a_worktree_is_picked_up_again(room: Room) -> None:
    crash_at(room, "free")
    saved = room.saved()
    assert (saved.state, saved.worktree) == ("reserved", "")

    (build,) = room.process()

    assert (build.state, build.id) == ("started", saved.id)


def test_a_crash_once_there_is_a_worktree_uses_the_same_one(
    room: Room, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(record: object, root: Path) -> None:
        raise Crash

    with monkeypatch.context() as patched:
        patched.setattr(building, "write_record", crash)
        with pytest.raises(Crash):
            room.process()
    saved = room.saved()
    assert (saved.state, saved.reservation) == ("reserved", "reservation-1")

    (build,) = room.process()

    assert (build.state, build.worktree) == ("started", saved.worktree)
    assert room.scripts.ran == ["free", "list", "check", "start"]


def test_a_crash_while_sending_is_never_sent_again(room: Room) -> None:
    crash_at(room, "start")
    assert (room.saved().state, room.saved().reason) == ("started", SENDING)

    room.process()

    assert room.scripts.ran == ["free", "start"]
    with pytest.raises(BuildError, match="has already started, or may have"):
        room.by_hand()


def test_a_dry_run_records_the_build_and_reserves_and_starts_nothing(room: Room) -> None:
    (build,) = room.process(dry_run=True)

    assert (build.state, build.id) == ("accepted", "")
    assert (room.scripts.ran, room.scripts.banners) == ([], [])
    assert not builds_root().exists()


def test_a_second_run_leaves_one_that_failed_or_is_waiting(room: Room) -> None:
    for state in ("failed", "waiting"):
        write_builds(room.folder, [Build(1, 60.0, "Ana", "turva", state, "why")])
        room.process()
        assert room.saved().state == state

    assert room.scripts.ran == []


def test_a_waiting_build_started_by_hand_uses_its_own_worktree(room: Room) -> None:
    room.scripts.start = ("waiting", "the reason")
    (waiting,) = room.process()
    room.scripts.start = ("started", "")

    build = room.by_hand()

    assert build == replace(waiting, state="started", reason="")
    assert room.scripts.ran == ["free", "start", "list", "check", "start"]
    check = room.scripts.commands[3]
    assert check[1:] == ["check", build.worktree, "--own", build.reservation]


def test_by_hand_a_worktree_in_use_is_left_alone_until_it_is_released(room: Room) -> None:
    room.scripts.start = ("waiting", "the reason")
    room.process()
    room.scripts.start = ("started", "")
    room.scripts.codes["check"] = 3

    build = room.by_hand()
    assert (build.state, "release reservation-1" in build.reason) == ("failed", True)

    room.scripts.held = []
    build = room.by_hand()
    assert (build.state, build.worktree) == ("started", str(room.home / "turva-3"))


def test_by_hand_the_reservations_must_be_readable(room: Room) -> None:
    room.scripts.start = ("waiting", "the reason")
    room.process()
    room.scripts.codes["list"] = 1

    assert room.by_hand().reason == "the reservations could not be read"
    assert room.scripts.ran == ["free", "start", "list"]


def test_everything_is_checked_again_by_hand(room: Room) -> None:
    room.scripts.start = ("failed", "the reason")
    room.process()
    room.scripts.ran.clear()
    entry = {"number": 1, "started_by": "Ana", "repository": "turva", "at": 60.0}
    story = room.folder / "stories" / "1.md"

    room.builders = "Bo"
    assert "not allowed" in room.by_hand().reason
    room.builders = "Ana"

    room.approved = {}
    assert "no longer approved" in room.by_hand().reason
    room.approved = {"turva": room.home / "gone"}
    assert "main checkout is missing" in room.by_hand().reason
    room.approved = {"turva": room.checkout}

    room.tell([])
    assert "no longer has this story" in room.by_hand().reason
    room.tell([{**entry, "started_by": "Bo"}])
    assert "no longer has this story" in room.by_hand().reason
    room.tell([entry])

    story.write_text("# Not a whole story\n", encoding="utf-8")
    assert "not a good one" in room.by_hand().reason
    story.rename(room.home / "moved.md")
    (room.home / "moved.md").write_text(STORY, encoding="utf-8")
    story.symlink_to(room.home / "moved.md")
    assert "is a link" in room.by_hand().reason

    building.START_BUILD.unlink()
    assert "scripts in mark-house-style are missing" in room.by_hand().reason
    assert room.scripts.ran == []


def test_by_hand_a_refused_or_unknown_build_and_another_folder_are_errors(room: Room) -> None:
    entry = {"number": 1, "started_by": "Ana", "repository": None, "at": 60.0}
    room.tell([entry])
    room.process()

    with pytest.raises(BuildError, match="may not be built: the repository named"):
        room.by_hand()
    with pytest.raises(BuildError, match="no build for user story 2"):
        room.by_hand(2)
    with pytest.raises(BuildError, match="not a meeting folder"):
        room.by_hand(folder=room.home)
    assert room.scripts.ran == []


def test_a_meeting_outside_the_recordings_is_never_built(room: Room) -> None:
    room.recordings = room.home / "elsewhere"
    room.recordings.mkdir()

    (build,) = room.process()

    assert (build.state, "not directly inside" in build.reason) == ("failed", True)
    assert room.scripts.ran == []


def test_two_kaikus_at_once_start_a_build_once(room: Room) -> None:
    started = threading.Event()
    results: list[str] = []

    def other() -> None:
        started.set()
        results.extend(build.state for build in room.process())

    thread = threading.Thread(target=other)

    def meanwhile(name: str) -> None:
        if name == "free" and not started.is_set():
            thread.start()
            started.wait(5)

    room.scripts.before = meanwhile
    room.process()
    thread.join(10)

    assert results == ["started"]
    assert room.scripts.ran == ["free", "start"]


def test_the_lock_is_given_back(room: Room) -> None:
    for _ in range(2):
        with builds_lock(room.folder):
            pass


def test_scripts_get_no_tokens_or_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "KAIKU_GITHUB_TOKEN", "GIT_DIR", "VIRTUAL_ENV"):
        monkeypatch.setenv(name, "made-up")

    assert "made-up" not in script_environment().values()
    done = run_script(["bash", "-c", 'echo "$GH_TOKEN$KAIKU_GITHUB_TOKEN."; exit 3'], 10)
    assert (done.stdout, done.returncode) == (".\n", 3)


def test_a_banner_that_fails_is_let_go(capsys: pytest.CaptureFixture[str]) -> None:
    send_banner("made up")

    assert "The banner was not sent: FileNotFoundError." in capsys.readouterr().err


TODAY = date(2026, 12, 4)


def old_record(root: Path, id: str, day: str, reservation: str = "released") -> Path:
    record = replace(RECORD, id=id, date=f"{day}T09:00:00+00:00", reservation=reservation)
    write_record(root, asdict(record), id)

    return root / id


def test_only_old_build_records_are_deleted(tmp_path: Path, room: Room) -> None:
    root = tmp_path / "builds"
    old = old_record(root, "old", "2026-11-03")
    kept = [
        old_record(root, "edge", "2026-11-04"),
        old_record(root, "new", "2026-12-01"),
        old_record(root, "held", "2026-01-01", "still-held"),
    ]
    room.scripts.held = ["still-held"]

    assert clean_builds(root, 30, TODAY, room.scripts.tools) == ["old"]

    assert not old.exists()
    assert all((folder / "build.json").is_file() for folder in kept)
    assert (room.folder / "stories" / "1.md").is_file()


def test_links_and_records_that_cannot_be_read_are_never_deleted(
    tmp_path: Path, room: Room
) -> None:
    root = tmp_path / "builds"
    outside = old_record(tmp_path / "outside", "linked", "2020-01-01")
    root.mkdir()
    (root / "linked").symlink_to(outside)
    (root / "file").write_text("made up", encoding="utf-8")
    (root / "empty").mkdir()
    old_record(root, "other", "2020-01-01").rename(root / "renamed")
    old_record(root, "undated", "some day")
    inside = old_record(root, "inner", "2020-01-01") / "build.json"
    inside.rename(tmp_path / "moved.json")
    inside.symlink_to(tmp_path / "moved.json")
    before = sorted(os.listdir(root))

    assert clean_builds(root, 30, TODAY, room.scripts.tools) == []

    assert sorted(os.listdir(root)) == before
    assert (outside / "build.json").is_file()
    assert room.scripts.ran == []


def test_nothing_is_deleted_through_a_linked_folder_or_without_the_reservations(
    tmp_path: Path, room: Room
) -> None:
    root = tmp_path / "builds"
    old = old_record(root, "old", "2020-01-01")
    (tmp_path / "link").symlink_to(root)
    assert clean_builds(tmp_path / "link", 30, TODAY, room.scripts.tools) == []
    assert clean_builds(tmp_path / "none", 30, TODAY, room.scripts.tools) == []

    room.scripts.codes["list"] = 1
    assert clean_builds(root, 30, TODAY, room.scripts.tools) == []
    assert old.exists()
