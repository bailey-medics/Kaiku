"""Tests for kaiku.meeting, with made-up meetings only: the repository is public."""

import json
from pathlib import Path
from typing import Any

import pytest

from kaiku.meeting import MeetingError, load_meeting


def write_meeting(folder: Path, data: dict[str, Any]) -> Path:
    (folder / "ana.webm").write_bytes(b"audio")
    (folder / "screen.webm").write_bytes(b"video")
    (folder / "meeting.json").write_text(json.dumps(data), encoding="utf-8")

    return folder


def good() -> dict[str, Any]:
    return {
        "date": "2026-12-04",
        "participants": [
            {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:03.120Z"}
        ],
        "screen": {"video": "screen.webm", "started_at": "2026-12-04T14:00:05.900Z"},
    }


def test_a_good_folder_loads(tmp_path: Path) -> None:
    meeting = load_meeting(write_meeting(tmp_path, good()))

    assert meeting.date.isoformat() == "2026-12-04"
    assert [person.name for person in meeting.participants] == ["Ana"]
    assert meeting.participants[0].audio == tmp_path / "ana.webm"
    assert meeting.participants[0].started_at.utcoffset() is not None
    assert meeting.screen is not None
    assert meeting.screen.video == tmp_path / "screen.webm"


def test_a_folder_with_no_manifest_is_refused(tmp_path: Path) -> None:
    with pytest.raises(MeetingError, match="no meeting.json"):
        load_meeting(tmp_path)


@pytest.mark.parametrize("key", ["date", "participants"])
def test_each_missing_top_level_field_is_named(tmp_path: Path, key: str) -> None:
    data = good()
    del data[key]

    with pytest.raises(MeetingError, match=f"{key} is missing"):
        load_meeting(write_meeting(tmp_path, data))


@pytest.mark.parametrize("screen", ["missing", None])
def test_a_meeting_with_no_screen_share_loads(tmp_path: Path, screen: str | None) -> None:
    data = good()
    if screen == "missing":
        del data["screen"]
    else:
        data["screen"] = None

    assert load_meeting(write_meeting(tmp_path, data)).screen is None


@pytest.mark.parametrize("key", ["name", "audio", "started_at"])
def test_each_missing_participant_field_is_named(tmp_path: Path, key: str) -> None:
    data = good()
    del data["participants"][0][key]

    with pytest.raises(MeetingError, match=f"participant 1: {key} is missing"):
        load_meeting(write_meeting(tmp_path, data))


@pytest.mark.parametrize("key", ["video", "started_at"])
def test_each_missing_screen_field_is_named(tmp_path: Path, key: str) -> None:
    data = good()
    del data["screen"][key]

    with pytest.raises(MeetingError, match=f"screen: {key} is missing"):
        load_meeting(write_meeting(tmp_path, data))


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    data = good()
    data["participants"][0]["audio"] = "bo.webm"

    with pytest.raises(MeetingError, match="audio file bo.webm is not in the folder"):
        load_meeting(write_meeting(tmp_path, data))


def test_a_start_time_with_no_timezone_is_refused(tmp_path: Path) -> None:
    data = good()
    data["screen"]["started_at"] = "2026-12-04T14:00:05"

    with pytest.raises(MeetingError, match="screen: started_at .* has no timezone"):
        load_meeting(write_meeting(tmp_path, data))


def test_a_start_time_that_is_not_a_time_is_refused(tmp_path: Path) -> None:
    data = good()
    data["participants"][0]["started_at"] = "soon"

    with pytest.raises(MeetingError, match="is not a date and time"):
        load_meeting(write_meeting(tmp_path, data))


def test_an_empty_participant_list_is_refused(tmp_path: Path) -> None:
    data = good()
    data["participants"] = []

    with pytest.raises(MeetingError, match="at least one person"):
        load_meeting(write_meeting(tmp_path, data))


def test_a_meeting_recorded_before_purposes_reads_as_dev(tmp_path: Path) -> None:
    assert load_meeting(write_meeting(tmp_path, good())).purpose == "dev"


def test_a_business_meeting_reads_as_business(tmp_path: Path) -> None:
    data = good()
    data["purpose"] = "business"

    assert load_meeting(write_meeting(tmp_path, data)).purpose == "business"


def test_an_unknown_purpose_is_refused_naming_both(tmp_path: Path) -> None:
    data = good()
    data["purpose"] = "party"

    with pytest.raises(MeetingError, match="purpose must be dev or business, not 'party'"):
        load_meeting(write_meeting(tmp_path, data))
