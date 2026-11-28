"""Tests for kaiku.clean."""

import json
from datetime import date
from pathlib import Path

from kaiku.clean import clean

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

    assert deleted == [old]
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
