"""Tests for kaiku.private. The people, the meeting and the worktree are made up."""

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from kaiku.builds import BuildError, BuildRecord
from kaiku.private import HIDDEN, find_private
from tests.test_builds import RECORD

PEOPLE = {"Bo L": "Bo Larkspur"}


def git(folder: Path, *args: str) -> None:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    safe = ["-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
    subprocess.run(
        ["git", "-C", str(folder), *identity, *safe, *args], check=True, capture_output=True
    )


def made_up_build(folder: Path) -> BuildRecord:
    """A build whose worktree is level with origin/main, and whose recordings have gone."""
    root = folder.resolve()
    meeting = root / "recordings" / "2026-12-04-1400"
    meeting.mkdir(parents=True)
    people = [{"name": "Zoë Quillfeather"}, {"name": "Cy O'Fern-Moss"}, {"name": "J Vetch"}]
    manifest = {"date": "2026-12-04", "participants": people}
    (meeting / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")

    worktree = root / "turva-2"
    worktree.mkdir()
    git(worktree, "init", "-q", "-b", "main")
    (worktree / "old.txt").write_text("Vetch was here already\n", encoding="utf-8")
    (worktree / "page.txt").write_text("one\n", encoding="utf-8")
    (worktree / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "One")
    git(worktree, "update-ref", "refs/remotes/origin/main", "HEAD")

    return replace(RECORD, worktree=str(worktree), meeting=str(meeting))


@pytest.fixture
def record(tmp_path: Path) -> BuildRecord:
    return made_up_build(tmp_path)


def found(record: BuildRecord) -> list[str]:
    return [str(finding) for finding in find_private(record, PEOPLE)[0]]


def put(record: BuildRecord, name: str, text: str = "nothing\n") -> Path:
    path = Path(record.worktree) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

    return path


def test_nothing_is_found_where_nothing_changed_or_git_ignores_it(record: BuildRecord) -> None:
    put(record, "ignored.txt", "Vetch\n")

    assert find_private(record, PEOPLE) == ([], 0)


def test_a_name_in_a_changed_file_gives_its_line_and_never_the_name(record: BuildRecord) -> None:
    put(record, "page.txt", "one\ntwo\nsaid Quillfeather\n")

    assert found(record) == ["page.txt:3"]


def test_a_name_in_an_untracked_file_in_a_new_folder(record: BuildRecord) -> None:
    put(record, "new/deep/file.ts", "// for Cy\n")

    assert found(record) == ["new/deep/file.ts:1"]


def test_a_name_in_a_files_or_folders_name_is_hidden(record: BuildRecord) -> None:
    put(record, "src/vetch-visits.ts", "Vetch\n")
    put(record, "bo_larkspur/a.ts")

    assert found(record) == [
        f"{HIDDEN}/a.ts: its name",
        f"src/{HIDDEN}: its name",
        f"src/{HIDDEN}:1",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Zoë",
        "ZOE",
        "Zoë",
        "quillfeather's",
        "cy_visits",
        "cy-visits",
        '"Cy"',
        "O'Fern",
        "O’Fern",
        "moss",
        "j  vetch",
        "Bo",
        "LARKSPUR",
    ],
)
def test_each_way_of_writing_a_name_is_found(record: BuildRecord, text: str) -> None:
    put(record, "page.txt", f"so {text} said\n")

    assert found(record) == ["page.txt:1"]


@pytest.mark.parametrize("text", ["cycle", "fancy", "mossy", "Bob", "vetches", "a J b", "bo1"])
def test_part_of_a_longer_word_or_an_initial_is_not_found(record: BuildRecord, text: str) -> None:
    put(record, "page.txt", f"so {text} said\n")

    assert found(record) == []


@pytest.mark.parametrize(
    "text",
    ["~/github/kaiku/recordings/x", "../recordings/", "recordings\\x", "see 2026-12-04-1400 now"],
)
def test_a_path_to_a_recording_is_found(record: BuildRecord, text: str) -> None:
    put(record, "page.txt", f"{text}\n")

    assert found(record) == ["page.txt:1"]


def test_a_link_to_a_recording_is_found_and_never_followed(record: BuildRecord) -> None:
    target = Path(record.meeting) / "stories" / "1.md"
    (Path(record.worktree) / "link").symlink_to(target)

    assert found(record) == ["link:1"]


def test_staged_committed_and_unreadable_text_are_all_searched(record: BuildRecord) -> None:
    worktree = Path(record.worktree)
    put(record, "committed.txt", "Vetch\n")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-q", "-m", "Two")
    put(record, "staged.txt", "Vetch\n")
    git(worktree, "add", "-A")
    (worktree / "bytes.bin").write_bytes(b"\xff\xfe Vetch \x00")

    assert found(record) == ["bytes.bin:1", "committed.txt:1", "staged.txt:1"]


def test_a_deleted_file_is_not_searched(record: BuildRecord) -> None:
    (Path(record.worktree) / "old.txt").unlink()

    assert find_private(record, PEOPLE) == ([], 1)


def test_the_whole_of_a_changed_file_is_searched(record: BuildRecord) -> None:
    put(record, "old.txt", "Vetch was here already\nmore\n")

    assert found(record) == ["old.txt:1"]


def test_a_worktree_that_cannot_be_read_is_an_error(record: BuildRecord, tmp_path: Path) -> None:
    below = Path(record.worktree) / "below"
    below.mkdir()

    for worktree in (tmp_path / "gone", tmp_path, below):
        with pytest.raises(BuildError, match="worktree"):
            find_private(replace(record, worktree=str(worktree)), PEOPLE)


def test_a_repository_inside_the_worktree_cannot_be_searched(record: BuildRecord) -> None:
    inner = Path(record.worktree) / "inner"
    inner.mkdir()
    git(inner, "init", "-q")
    (inner / "file.txt").write_text("Vetch\n", encoding="utf-8")
    git(inner, "add", "-A")
    git(inner, "commit", "-q", "-m", "One")

    with pytest.raises(BuildError, match="could not be read"):
        find_private(record, PEOPLE)


@pytest.mark.parametrize(
    "text", ["", "{", "{}", '{"participants": []}', '{"participants": [{"name": " "}]}', "[]"]
)
def test_a_meeting_that_cannot_be_read_is_an_error(record: BuildRecord, text: str) -> None:
    (Path(record.meeting) / "meeting.json").write_text(text, encoding="utf-8")

    with pytest.raises(BuildError, match="meeting"):
        find_private(record, PEOPLE)
