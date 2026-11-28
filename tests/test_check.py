"""Tests for kaiku.detect.check."""

import json
from pathlib import Path
from typing import Any

import pytest

from kaiku.detect.check import TEXT_FIELDS, CheckError, check_meeting


def good(number: int) -> dict[str, Any]:
    request: dict[str, Any] = {field: f"some {field}" for field in TEXT_FIELDS}
    request.update(
        number=number,
        at=10.0,
        ends_at=20.0,
        transcript=[{"speaker": "Ana", "at": 10.0, "text": "Kaiku issue, make it blue"}],
    )

    return request


def folder_with(tmp_path: Path, requests: dict[int, Any], triggers: int = 1) -> Path:
    (tmp_path / "triggers.json").write_text(
        json.dumps([{"number": n} for n in range(1, triggers + 1)]), encoding="utf-8"
    )
    (tmp_path / "requests").mkdir()
    for number, request in requests.items():
        (tmp_path / "requests" / f"{number}.json").write_text(json.dumps(request), encoding="utf-8")

    return tmp_path


def test_good_requests_pass(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: good(1), 2: good(2)}, triggers=2)

    assert [r["number"] for r in check_meeting(folder)] == [1, 2]


def test_a_missing_request_is_named(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: good(1)}, triggers=2)

    with pytest.raises(CheckError, match="requests/2.json is missing"):
        check_meeting(folder)


@pytest.mark.parametrize("field", [*TEXT_FIELDS, "at", "ends_at", "transcript"])
def test_each_missing_field_is_named(tmp_path: Path, field: str) -> None:
    request = good(1)
    del request[field]

    with pytest.raises(CheckError, match=f"requests/1.json: {field}"):
        check_meeting(folder_with(tmp_path, {1: request}))


def test_a_wrong_number_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="number must be 1"):
        check_meeting(folder_with(tmp_path, {1: good(2)}))


def test_an_end_before_the_start_is_refused(tmp_path: Path) -> None:
    request = good(1)
    request["ends_at"] = 5.0

    with pytest.raises(CheckError, match="ends_at must not be before at"):
        check_meeting(folder_with(tmp_path, {1: request}))


def test_a_transcript_line_without_text_is_refused(tmp_path: Path) -> None:
    request = good(1)
    request["transcript"] = [{"speaker": "Ana", "at": 10.0}]

    with pytest.raises(CheckError, match="transcript line 1"):
        check_meeting(folder_with(tmp_path, {1: request}))


def test_bad_json_is_refused(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {})
    (folder / "requests" / "1.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(CheckError, match="not valid JSON"):
        check_meeting(folder)


def test_a_folder_with_no_triggers_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="no triggers.json"):
        check_meeting(tmp_path)
