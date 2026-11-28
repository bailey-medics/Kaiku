"""Tests for kaiku.business and the Drive upload, with a fake sheet and no Google."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from kaiku.business import (
    CHANGES,
    BusinessError,
    check_business,
    check_live_business,
    publish_business,
    published_business,
    restore_business,
    said_word_for_word,
    write_open_actions,
)
from kaiku.meeting import Meeting, Participant
from kaiku.sheet import COLUMNS, DriveUploader, Sheet, SheetError
from kaiku.transcribe.whisper import Transcript, Word, save_transcript
from tests.test_sheet import FakeWorksheet

START = datetime(2026, 12, 4, 14, 0, tzinfo=UTC)
SAID = "so the contract went to the bank yesterday and Kaiku action for Bo call them"


def open_row(id: str, action: str) -> list[str]:
    cells = [""] * len(COLUMNS)
    cells[0], cells[1], cells[4] = id, action, "Open"
    return cells


def business_folder(
    folder: Path,
    *,
    actions: dict[int, dict[str, Any]] | None = None,
    ticks: list[dict[str, Any]] | None = None,
    frame_size: list[int] | None = None,
) -> tuple[Meeting, Sheet, FakeWorksheet]:
    words = tuple(Word(text, i * 0.5, i * 0.5 + 0.3) for i, text in enumerate(SAID.split()))
    save_transcript(Transcript("Ana", "small.en", words), folder / "transcripts" / "ana.json")

    entries = [
        {"number": 1, "kind": "issue", "frame_size": None},
        {"number": 2, "kind": "action", "frame_size": frame_size},
    ]
    (folder / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")

    worksheet = FakeWorksheet([list(COLUMNS), open_row("1", "Send the contract")])
    sheet = Sheet(worksheet)
    write_open_actions(folder, sheet.open_actions())

    (folder / "actions").mkdir()
    for number, action in (actions if actions is not None else {2: an_action(2)}).items():
        (folder / "actions" / f"{number}.json").write_text(json.dumps(action), encoding="utf-8")
    if ticks is not None:
        (folder / "ticks.json").write_text(json.dumps(ticks), encoding="utf-8")

    ana = Participant("Ana", folder / "ana.webm", START)
    meeting = Meeting(folder, date(2026, 12, 4), (ana,), None, purpose="business")

    return meeting, sheet, worksheet


def an_action(number: int, **values: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "number": number,
        "action": "Call the bank",
        "owner": "Bo",
        "due": "Tuesday",
        "raised_by": "Ana",
        "at": 7.5,
        "crop": None,
        "transcript": [{"speaker": "Ana", "at": 7.5, "text": "Kaiku action for Bo, call them"}],
    }
    data.update(values)
    return data


DONE = {"id": "1", "status": "done", "quote": "The contract went to the bank, yesterday"}


def test_the_open_actions_are_written_from_the_sheet(tmp_path: Path) -> None:
    business_folder(tmp_path)

    (row,) = json.loads((tmp_path / "actions-open.json").read_text(encoding="utf-8"))
    assert (row["id"], row["action"], row["status"]) == ("1", "Send the contract", "Open")


def test_good_actions_and_ticks_pass(tmp_path: Path) -> None:
    business_folder(tmp_path, ticks=[DONE])

    actions, ticks = check_business(tmp_path, {})

    assert [a["number"] for a in actions] == [2]
    assert ticks == [DONE]


def test_a_tick_of_an_action_that_is_not_open_is_refused(tmp_path: Path) -> None:
    business_folder(tmp_path, ticks=[{**DONE, "id": "9"}])

    with pytest.raises(BusinessError, match="id '9' is not an open action"):
        check_business(tmp_path, {})


def test_a_quote_that_was_not_said_is_refused(tmp_path: Path) -> None:
    business_folder(tmp_path, ticks=[{**DONE, "quote": "the contract is signed"}])

    with pytest.raises(BusinessError, match="is not in the transcript"):
        check_business(tmp_path, {})


def test_a_quote_must_be_words_said_together_in_order() -> None:
    speakers = [["the", "contract", "went", "to", "the", "bank"]]

    assert said_word_for_word("Contract went, to the", speakers)
    assert not said_word_for_word("the bank went", speakers)
    assert not said_word_for_word("", speakers)


def test_an_owner_not_in_the_people_map_is_refused(tmp_path: Path) -> None:
    business_folder(tmp_path, actions={2: an_action(2, owner="Cy")})

    with pytest.raises(BusinessError, match="owner 'Cy' is not in the people map"):
        check_business(tmp_path, {"ana_laptop": "Ana", "Bo": "Bo B"})


def test_an_unknown_owner_is_allowed(tmp_path: Path) -> None:
    business_folder(tmp_path, actions={2: an_action(2, owner="unknown")})

    assert check_business(tmp_path, {"Bo": "Bo B"})[0][0]["owner"] == "unknown"


def test_a_missing_action_is_named(tmp_path: Path) -> None:
    business_folder(tmp_path, actions={})

    with pytest.raises(BusinessError, match="actions/2.json is missing"):
        check_business(tmp_path, {})


def test_an_action_crop_is_widened_like_a_requests(tmp_path: Path) -> None:
    crop = {"x": 700, "y": 300, "width": 100, "height": 40}
    business_folder(tmp_path, actions={2: an_action(2, crop=crop)}, frame_size=[1536, 752])

    (action,), _ = check_business(tmp_path, {})

    assert action["crop"] == {"x": 510, "y": 160, "width": 480, "height": 320}


def test_new_actions_are_appended_and_done_ones_ticked(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path, ticks=[DONE])

    changes = publish_business(meeting, sheet, {"Bo": "Bo B"}, uploader=None, dry_run=False)

    ticked, added = worksheet.rows[1], worksheet.rows[2]
    assert ticked[COLUMNS.index("Status")] == "Done"
    assert ticked[COLUMNS.index("Done on")] == "4 December 2026"
    assert ticked[COLUMNS.index("Evidence")] == '"The contract went to the bank, yesterday"'
    assert added[:7] == ["2", "Call the bank", "Bo B", "Tuesday", "Open", "4 December 2026", "Ana"]
    assert added[COLUMNS.index("Meeting")] == tmp_path.name
    assert changes == [
        "- **Added 2:** Call the bank, for Bo B.",
        '- **Ticked 1:** "The contract went to the bank, yesterday"',
    ]


def test_a_second_run_changes_nothing(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path, ticks=[DONE])
    publish_business(meeting, sheet, {}, uploader=None, dry_run=False)
    before = [list(row) for row in worksheet.rows]

    assert publish_business(meeting, sheet, {}, uploader=None, dry_run=False) == []
    assert worksheet.rows == before


def test_an_unsure_tick_is_noted_and_leaves_the_status_open(tmp_path: Path) -> None:
    unsure = {**DONE, "status": "unsure"}
    meeting, sheet, worksheet = business_folder(tmp_path, ticks=[unsure])

    publish_business(meeting, sheet, {}, uploader=None, dry_run=False)

    row = worksheet.rows[1]
    assert row[COLUMNS.index("Status")] == "Open"
    assert row[COLUMNS.index("Evidence")] == (
        'Unsure on 4 December 2026: "The contract went to the bank, yesterday"'
    )


def test_a_dry_run_writes_the_changes_and_leaves_the_sheet(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path, ticks=[DONE])
    before = [list(row) for row in worksheet.rows]

    publish_business(meeting, None, {}, uploader=None, dry_run=True)

    assert worksheet.rows == before
    text = (tmp_path / CHANGES).read_text(encoding="utf-8")
    assert "- **Add:** Call the bank, for Bo." in text
    assert '- **Tick 1:** "The contract went to the bank, yesterday"' in text


class FakeUploader:
    def __init__(self) -> None:
        self.uploads: list[tuple[Path, str]] = []

    def upload(self, path: Path, name: str) -> str:
        self.uploads.append((path, name))
        return "https://drive.google.com/file/d/abc/view"


def test_an_action_with_a_crop_has_its_screenshot_uploaded_and_linked(tmp_path: Path) -> None:
    crop = {"x": 0, "y": 0, "width": 480, "height": 320}
    meeting, sheet, worksheet = business_folder(tmp_path, actions={2: an_action(2, crop=crop)})
    (tmp_path / "frames").mkdir()
    (tmp_path / "frames" / "2-crop.png").write_bytes(b"png")
    uploader = FakeUploader()

    publish_business(meeting, sheet, {}, uploader=uploader, dry_run=False)

    assert uploader.uploads == [(tmp_path / "frames" / "2-crop.png", f"{tmp_path.name}-2.png")]
    link = worksheet.rows[2][COLUMNS.index("Screenshot")]
    assert link == "https://drive.google.com/file/d/abc/view"


def test_an_action_without_a_crop_leaves_the_screenshot_empty(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path)
    uploader = FakeUploader()

    publish_business(meeting, sheet, {}, uploader=uploader, dry_run=False)

    assert uploader.uploads == []
    assert worksheet.rows[2][COLUMNS.index("Screenshot")] == ""


class FakeResponse:
    def __init__(self, status: int, data: dict[str, Any]) -> None:
        self.status_code = status
        self._data = data
        self.text = json.dumps(data)

    def json(self) -> dict[str, Any]:
        return self._data


def test_the_drive_upload_posts_to_the_shared_drive_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    posts: list[dict[str, Any]] = []

    class FakeSession:
        def __init__(self, credentials: object) -> None:
            pass

        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            posts.append({"url": url, **kwargs})
            return FakeResponse(200, {"id": "abc"})

    monkeypatch.setattr(
        "google.oauth2.service_account.Credentials.from_service_account_file",
        lambda path, scopes: object(),
    )
    monkeypatch.setattr("google.auth.transport.requests.AuthorizedSession", FakeSession)
    picture = tmp_path / "2-crop.png"
    picture.write_bytes(b"PNGDATA")

    link = DriveUploader(key=tmp_path / "key.json", folder_id="folder1").upload(picture, "m-2.png")

    assert link == "https://drive.google.com/file/d/abc/view"
    (post,) = posts
    assert post["params"]["supportsAllDrives"] == "true"
    assert post["params"]["uploadType"] == "multipart"
    assert post["headers"]["Content-Type"].startswith("multipart/related; boundary=")
    assert b'"parents": ["folder1"]' in post["data"]
    assert b"PNGDATA" in post["data"]


def test_a_refused_drive_upload_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class RefusingSession:
        def __init__(self, credentials: object) -> None:
            pass

        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            return FakeResponse(403, {"error": "no storage quota"})

    monkeypatch.setattr(
        "google.oauth2.service_account.Credentials.from_service_account_file",
        lambda path, scopes: object(),
    )
    monkeypatch.setattr("google.auth.transport.requests.AuthorizedSession", RefusingSession)
    picture = tmp_path / "2-crop.png"
    picture.write_bytes(b"PNGDATA")

    with pytest.raises(SheetError, match="Drive refused 2-crop.png: 403"):
        DriveUploader(key=tmp_path / "key.json", folder_id="folder1").upload(picture, "m-2.png")


# Live business meetings.


def live_entries(folder: Path, entries: list[dict[str, Any]]) -> None:
    (folder / "live").mkdir(exist_ok=True)
    (folder / "live" / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")


def test_a_live_action_is_appended_once(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path)
    entry = {"number": 2, "kind": "action", "frame": None}

    first = publish_business(meeting, sheet, {}, uploader=None, dry_run=False, triggers=[entry])
    second = publish_business(meeting, sheet, {}, uploader=None, dry_run=False, triggers=[entry])

    assert first == ["- **Added 2:** Call the bank, for Bo."]
    assert second == []
    assert len(worksheet.rows) == 3


def test_a_live_tick_of_an_action_added_live_is_allowed(tmp_path: Path) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path)
    live_entries(tmp_path, [{"number": 2, "kind": "action"}, {"number": 3, "kind": "done"}])
    publish_business(
        meeting, sheet, {}, uploader=None, dry_run=False, triggers=[{"number": 2, "kind": "action"}]
    )
    tick = {"id": "2", "status": "done", "quote": "call them", "trigger": 3}
    (tmp_path / "ticks.json").write_text(json.dumps([tick]), encoding="utf-8")

    check_live_business(tmp_path, 3, {})
    publish_business(
        meeting, sheet, {}, uploader=None, dry_run=False, triggers=[{"number": 3, "kind": "done"}]
    )

    assert worksheet.rows[2][COLUMNS.index("Status")] == "Done"


def test_a_live_tick_of_an_id_not_open_at_the_start_is_refused(tmp_path: Path) -> None:
    business_folder(tmp_path)
    live_entries(tmp_path, [{"number": 3, "kind": "done"}])
    tick = {"id": "5", "status": "done", "quote": "call them", "trigger": 3}
    (tmp_path / "ticks.json").write_text(json.dumps([tick]), encoding="utf-8")

    with pytest.raises(BusinessError, match="id '5' is not an open action"):
        check_live_business(tmp_path, 3, {})


def test_the_final_pass_keeps_live_rows_and_ticks_and_updates_a_rewritten_row(
    tmp_path: Path,
) -> None:
    meeting, sheet, worksheet = business_folder(tmp_path, ticks=[DONE])
    publish_business(meeting, sheet, {}, uploader=None, dry_run=False)  # live: row 2, tick 1
    kept, applied = published_business(tmp_path)

    # Claude rewrites both from the whole transcript, dropping what Kaiku keeps.
    rewritten = an_action(2, action="Call the bank about the loan")
    (tmp_path / "actions" / "2.json").write_text(json.dumps(rewritten), encoding="utf-8")
    (tmp_path / "ticks.json").write_text(json.dumps([DONE]), encoding="utf-8")
    restore_business(tmp_path, kept, applied)
    rows_before = len(worksheet.rows)

    changes = publish_business(meeting, sheet, {}, uploader=None, dry_run=False)

    assert changes == ["- **Updated 2:** Call the bank about the loan, for Bo."]
    assert len(worksheet.rows) == rows_before
    assert worksheet.rows[2][COLUMNS.index("Action")] == "Call the bank about the loan"
    assert worksheet.rows[1][COLUMNS.index("Evidence")] == f'"{DONE["quote"]}"'


def test_the_final_review_still_ticks_an_action_reported_done_without_a_trigger(
    tmp_path: Path,
) -> None:
    # No "Kaiku done" was said, but the meeting reported the contract sent.
    meeting, sheet, worksheet = business_folder(tmp_path, actions={})
    entries = [{"number": 1, "kind": "issue", "frame_size": None}]
    (tmp_path / "triggers.json").write_text(json.dumps(entries), encoding="utf-8")
    (tmp_path / "ticks.json").write_text(json.dumps([DONE]), encoding="utf-8")

    check_business(tmp_path, {})
    publish_business(meeting, sheet, {}, uploader=None, dry_run=False)

    assert worksheet.rows[1][COLUMNS.index("Status")] == "Done"
