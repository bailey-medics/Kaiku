"""Tests for kaiku.clean."""

import json
from datetime import date
from pathlib import Path

import pytest

from kaiku.clean import Cleaned, clean
from kaiku.cli import main
from kaiku.settings import DEFAULTS

TODAY = date(2027, 3, 1)


def folder(recordings: Path, name: str, held: str | None) -> Path:
    path = recordings / name
    path.mkdir(parents=True)
    if held is not None:
        (path / "meeting.json").write_text(json.dumps({"date": held}), encoding="utf-8")

    return path


def test_folders_past_the_limit_are_deleted_and_newer_ones_kept(tmp_path: Path) -> None:
    old = folder(tmp_path, "old", "2026-11-01")
    edge = folder(tmp_path, "edge", "2026-12-01")
    new = folder(tmp_path, "new", "2027-02-20")

    deleted = clean(tmp_path, keep_days=90, today=TODAY)

    assert deleted == [Cleaned(old, kept_stories=False)]
    assert not old.exists()
    assert edge.exists()
    assert new.exists()


def test_folders_without_a_readable_date_are_left_alone(tmp_path: Path) -> None:
    bare = folder(tmp_path, "bare", None)
    broken = folder(tmp_path, "broken", "soon")

    assert clean(tmp_path, keep_days=1, today=TODAY) == []
    assert bare.exists()
    assert broken.exists()


def test_a_link_is_never_followed(tmp_path: Path) -> None:
    outside = folder(tmp_path / "outside", "keep", "2020-01-01")
    recordings = tmp_path / "recordings"
    recordings.mkdir()
    (recordings / "link").symlink_to(outside, target_is_directory=True)

    assert clean(recordings, keep_days=1, today=TODAY) == []
    assert outside.exists()


def test_no_recordings_folder_deletes_nothing(tmp_path: Path) -> None:
    assert clean(tmp_path / "missing", keep_days=1, today=TODAY) == []


def full_folder(recordings: Path, name: str, held: str, *, story: bool = True) -> Path:
    """A meeting folder with one of everything Kaiku makes, and maybe a written story."""
    path = folder(recordings, name, held)
    for inside in ("transcripts", "frames", "story-frames", "live", "requests"):
        (path / inside).mkdir()
        (path / inside / "1.json").write_text("private", encoding="utf-8")
    for file in ("ana.webm", "triggers.json", "stories.json", "story-numbers.json"):
        (path / file).write_text("private", encoding="utf-8")
    if story:
        (path / "stories").mkdir()
        (path / "stories" / "1.md").write_text("the story", encoding="utf-8")

    return path


def everything_in(path: Path) -> list[str]:
    return sorted(str(inside.relative_to(path)) for inside in path.rglob("*"))


def test_an_old_folder_with_stories_is_emptied_down_to_them(tmp_path: Path) -> None:
    old = full_folder(tmp_path, "old", "2026-11-01")

    assert clean(tmp_path, keep_days=90, today=TODAY) == [Cleaned(old, kept_stories=True)]

    assert everything_in(old) == ["meeting.json", "stories", "stories/1.md"]
    assert (old / "stories" / "1.md").read_text(encoding="utf-8") == "the story"
    assert json.loads((old / "meeting.json").read_text(encoding="utf-8"))["date"] == "2026-11-01"


def test_an_old_folder_with_no_stories_is_deleted_whole(tmp_path: Path) -> None:
    old = full_folder(tmp_path, "old", "2026-11-01", story=False)

    assert clean(tmp_path, keep_days=90, today=TODAY) == [Cleaned(old, kept_stories=False)]
    assert not old.exists()


def test_an_old_folder_with_an_empty_stories_folder_is_deleted_whole(tmp_path: Path) -> None:
    old = full_folder(tmp_path, "old", "2026-11-01", story=False)
    (old / "stories").mkdir()

    clean(tmp_path, keep_days=90, today=TODAY)

    assert not old.exists()


def test_a_folder_with_stories_inside_the_limit_is_left_alone(tmp_path: Path) -> None:
    new = full_folder(tmp_path, "new", "2027-02-20")
    before = everything_in(new)

    assert clean(tmp_path, keep_days=90, today=TODAY) == []
    assert everything_in(new) == before


def test_cleaning_a_second_time_changes_nothing(tmp_path: Path) -> None:
    old = full_folder(tmp_path, "old", "2026-11-01")
    clean(tmp_path, keep_days=90, today=TODAY)
    before = everything_in(old)

    assert clean(tmp_path, keep_days=90, today=TODAY) == []
    assert everything_in(old) == before


def test_a_link_inside_an_old_folder_is_removed_but_not_what_it_points_to(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    recordings = tmp_path / "recordings"
    old = full_folder(recordings, "old", "2026-11-01")
    (old / "link").symlink_to(outside, target_is_directory=True)
    (old / "file-link").symlink_to(outside / "keep.txt")

    clean(recordings, keep_days=90, today=TODAY)

    assert everything_in(old) == ["meeting.json", "stories", "stories/1.md"]
    assert (outside / "keep.txt").is_file()


def test_a_stories_folder_that_is_a_link_does_not_count(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "1.md").write_text("elsewhere", encoding="utf-8")
    recordings = tmp_path / "recordings"
    old = full_folder(recordings, "old", "2026-11-01", story=False)
    (old / "stories").symlink_to(outside, target_is_directory=True)

    clean(recordings, keep_days=90, today=TODAY)

    assert not old.exists()
    assert (outside / "1.md").is_file()


def test_the_command_says_which_were_deleted_and_which_emptied(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KAIKU_KEEP_DAYS", "90")
    told = full_folder(tmp_path, "a-told", "2020-01-01")
    plain = full_folder(tmp_path, "b-plain", "2020-01-01", story=False)

    assert main(["clean", "--recordings", str(tmp_path)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"Emptied {told}, and kept its user stories",
        f"Deleted {plain}",
        "Cleaned up 2 meeting folders older than 90 days.",
    ]

    assert main(["clean", "--recordings", str(tmp_path)]) == 0
    assert capsys.readouterr().out == "Cleaned up 0 meeting folders older than 90 days.\n"
