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


def folder_with(
    tmp_path: Path,
    requests: dict[int, Any],
    triggers: int = 1,
    frame_size: list[int] | None = None,
) -> Path:
    entries = [{"number": n, "frame_size": frame_size} for n in range(1, triggers + 1)]
    (tmp_path / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")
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


def with_crop(x: int, y: int, width: int, height: int) -> dict[str, Any]:
    request = good(1)
    request["crop"] = {"x": x, "y": y, "width": width, "height": height}

    return request


def test_a_big_crop_inside_the_frame_is_kept_as_it_is(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: with_crop(100, 50, 600, 400)}, frame_size=[1536, 752])

    (request,) = check_meeting(folder)

    assert request["crop"] == {"x": 100, "y": 50, "width": 600, "height": 400}


def test_a_small_crop_is_widened_about_its_centre_and_saved(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: with_crop(700, 300, 100, 40)}, frame_size=[1536, 752])

    (request,) = check_meeting(folder)

    widened = {"x": 510, "y": 160, "width": 480, "height": 320}
    assert request["crop"] == widened
    saved = json.loads((folder / "requests" / "1.json").read_text(encoding="utf-8"))
    assert saved["crop"] == widened


def test_a_small_crop_in_a_corner_is_widened_but_stays_inside(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: with_crop(1500, 730, 30, 20)}, frame_size=[1536, 752])

    (request,) = check_meeting(folder)

    assert request["crop"] == {"x": 1056, "y": 432, "width": 480, "height": 320}


def test_a_crop_in_a_frame_smaller_than_the_minimum_is_the_whole_frame(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, {1: with_crop(10, 10, 50, 50)}, frame_size=[400, 300])

    (request,) = check_meeting(folder)

    assert request["crop"] == {"x": 0, "y": 0, "width": 400, "height": 300}


@pytest.mark.parametrize(
    "box", [(-1, 0, 500, 400), (0, 0, 1537, 400), (1200, 500, 400, 300), (10, 10, 0, 50)]
)
def test_a_crop_outside_the_frame_is_refused(
    tmp_path: Path, box: tuple[int, int, int, int]
) -> None:
    folder = folder_with(tmp_path, {1: with_crop(*box)}, frame_size=[1536, 752])

    with pytest.raises(CheckError, match="crop must lie inside the 1536 by 752 frame"):
        check_meeting(folder)


def test_a_crop_that_is_not_whole_numbers_is_refused(tmp_path: Path) -> None:
    request = good(1)
    request["crop"] = {"x": 1.5, "y": 0, "width": 500, "height": 400}

    with pytest.raises(CheckError, match="whole numbers"):
        check_meeting(folder_with(tmp_path, {1: request}, frame_size=[1536, 752]))


def test_a_crop_with_no_screen_shared_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="no screen was shared"):
        check_meeting(folder_with(tmp_path, {1: with_crop(0, 0, 500, 400)}))


def test_a_null_crop_passes_with_or_without_a_frame(tmp_path: Path) -> None:
    request = good(1)
    request["crop"] = None

    assert check_meeting(folder_with(tmp_path, {1: request}, frame_size=[1536, 752]))


def test_a_folder_with_no_triggers_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="no triggers.json"):
        check_meeting(tmp_path)


def test_only_issue_triggers_need_a_request(tmp_path: Path) -> None:
    entries = [{"number": 1, "kind": "issue"}, {"number": 2, "kind": "action"}]
    (tmp_path / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")
    (tmp_path / "requests").mkdir()
    (tmp_path / "requests" / "1.json").write_text(json.dumps(good(1)), encoding="utf-8")

    assert [r["number"] for r in check_meeting(tmp_path)] == [1]
