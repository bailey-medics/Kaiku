"""Tests for kaiku.sheet, with a fake worksheet: no test reaches Google."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from gspread.utils import ValidationConditionType, a1_to_rowcol

from kaiku.settings import DEFAULTS, load_settings
from kaiku.sheet import (
    COLUMNS,
    Action,
    Sheet,
    SheetError,
    header_differences,
    load_people,
    open_sheet,
    owner_name,
    set_up,
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


class FakeWorksheet:
    """A grid of cells, changed as gspread would change it."""

    def __init__(self, rows: list[list[str]] | None = None) -> None:
        self.rows = [list(row) for row in rows or []]
        self.validations: list[tuple[str, ValidationConditionType, list[str]]] = []

    def get_all_values(self) -> object:
        return [list(row) for row in self.rows]

    def append_row(self, values: Sequence[str | int | float]) -> object:
        self.rows.append([str(value) for value in values])
        return {}

    def update_cell(self, row: int, col: int, value: int | float | str) -> object:
        raise AssertionError("gspread's update_cell runs formulas, so it must not be used")

    def update(self, values: Any, range_name: str | None = None, raw: bool = True) -> object:
        assert raw, "only raw values are never run as formulas"
        assert range_name is not None
        if range_name.startswith("A1:"):
            self.rows[:1] = [list(values[0])]
            return {}

        row, col = a1_to_rowcol(range_name)
        while len(self.rows) < row:
            self.rows.append([])
        cells = self.rows[row - 1]
        while len(cells) < col:
            cells.append("")
        cells[col - 1] = str(values[0][0])
        return {}

    def add_validation(
        self,
        range: str,
        condition_type: ValidationConditionType,
        values: Any,
        inputMessage: str | None = None,
        strict: bool = False,
        showCustomUi: bool = False,
    ) -> object:
        self.validations.append((range, condition_type, list(values)))
        return {}


def row(id: str, action: str, status: str = "Open") -> list[str]:
    cells = [""] * len(COLUMNS)
    cells[0], cells[1], cells[4] = id, action, status
    return cells


def sheet_with(*rows: list[str]) -> tuple[Sheet, FakeWorksheet]:
    worksheet = FakeWorksheet([list(COLUMNS), *rows])
    return Sheet(worksheet), worksheet


def new_action(action: str) -> Action:
    return Action(
        id="",
        action=action,
        owner="Ana",
        due="11 December 2026",
        status="Open",
        raised_on="4 December 2026",
        raised_by="Bo",
        done_on="",
        evidence="",
        meeting="2026-12-04-1400",
        screenshot="",
    )


def test_every_action_row_is_read_skipping_blank_ones() -> None:
    sheet, _ = sheet_with(row("1", "Send the contract"), [""] * 3, row("2", "Book a room", "done"))

    actions = sheet.actions()

    assert [(a.id, a.action, a.status) for a in actions] == [
        ("1", "Send the contract", "Open"),
        ("2", "Book a room", "Done"),
    ]
    assert [a.id for a in sheet.open_actions()] == ["1"]


def test_a_status_typed_by_hand_must_be_one_of_the_three() -> None:
    sheet, _ = sheet_with(row("1", "Send the contract", "Maybe"))

    with pytest.raises(SheetError, match="row 2: Status must be Open, Done or Dropped"):
        sheet.actions()


def test_a_new_action_is_appended_with_the_next_id() -> None:
    sheet, worksheet = sheet_with(row("1", "Send the contract"), row("7", "Book a room"))

    added = sheet.append(new_action("Call the bank"))

    assert added.id == "8"
    assert worksheet.rows[-1][:5] == ["8", "Call the bank", "Ana", "11 December 2026", "Open"]
    assert len(worksheet.rows[-1]) == len(COLUMNS)


def test_the_first_action_in_an_empty_sheet_is_one() -> None:
    sheet, _ = sheet_with()

    assert sheet.append(new_action("Call the bank")).id == "1"


def test_ticking_an_action_sets_done_its_day_and_the_quote() -> None:
    sheet, worksheet = sheet_with(row("1", "Send the contract"), row("2", "Book a room"))

    sheet.tick("2", "4 December 2026", '"The room is booked," said Bo.')

    ticked = worksheet.rows[2]
    assert ticked[COLUMNS.index("Status")] == "Done"
    assert ticked[COLUMNS.index("Done on")] == "4 December 2026"
    assert ticked[COLUMNS.index("Evidence")] == '"The room is booked," said Bo.'
    assert worksheet.rows[1][COLUMNS.index("Status")] == "Open"


def test_a_note_is_added_to_the_evidence_without_changing_the_status() -> None:
    first = row("1", "Send the contract")
    first[COLUMNS.index("Evidence")] = "Earlier note"
    sheet, worksheet = sheet_with(first)

    sheet.add_note("1", "Unsure: Ana said it was nearly done.")

    assert worksheet.rows[1][COLUMNS.index("Evidence")] == (
        "Earlier note\nUnsure: Ana said it was nearly done."
    )
    assert worksheet.rows[1][COLUMNS.index("Status")] == "Open"


def test_changed_text_that_looks_like_a_formula_is_saved_as_text() -> None:
    worksheet = FakeWorksheet([list(COLUMNS), row("1", "Old words")])

    Sheet(worksheet).update_action("1", action="=1+1", owner="Ana", due="=2+2")

    assert worksheet.rows[1][1:4] == ["=1+1", "Ana", "=2+2"]


def test_an_id_that_does_not_exist_is_refused() -> None:
    sheet, _ = sheet_with(row("1", "Send the contract"))

    with pytest.raises(SheetError, match="no action with ID '9'"):
        sheet.tick("9", "4 December 2026", "quote")


def test_an_empty_sheet_is_set_up_with_the_header_and_the_status_dropdown() -> None:
    worksheet = FakeWorksheet()

    assert set_up(worksheet) == []

    assert worksheet.rows == [list(COLUMNS)]
    ((cells, condition, values),) = worksheet.validations
    assert cells == "E2:E2000"
    assert condition == ValidationConditionType.one_of_list
    assert values == ["Open", "Done", "Dropped"]


def test_a_sheet_already_set_up_is_checked_and_left_alone() -> None:
    worksheet = FakeWorksheet([list(COLUMNS), row("1", "Send the contract")])

    assert set_up(worksheet) == []
    assert worksheet.validations == []
    assert len(worksheet.rows) == 2


def test_a_wrong_header_is_described_column_by_column() -> None:
    header = list(COLUMNS)
    header[2] = "Who"
    header.append("Notes")

    differences = header_differences(header)

    assert differences == [
        "column C should be 'Owner', not 'Who'",
        "columns after 'Screenshot' should be empty, not ['Notes']",
    ]
    assert set_up(FakeWorksheet([header])) == differences


def test_reading_a_sheet_with_a_wrong_header_is_refused() -> None:
    sheet = Sheet(FakeWorksheet([["Task", "Who"]]))

    with pytest.raises(SheetError, match="header is not as expected"):
        sheet.actions()


def test_opening_needs_the_sheet_id_and_the_key(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"KAIKU_GOOGLE_KEY={tmp_path / 'missing.json'}\n", encoding="utf-8")

    with pytest.raises(SheetError, match="KAIKU_SHEET_ID is not set"):
        open_sheet(load_settings(env))

    env.write_text(
        f"KAIKU_SHEET_ID=abc\nKAIKU_GOOGLE_KEY={tmp_path / 'missing.json'}\n", encoding="utf-8"
    )
    with pytest.raises(SheetError, match="missing.json does not exist"):
        open_sheet(load_settings(env))


def test_owners_are_named_through_the_people_map(tmp_path: Path) -> None:
    path = tmp_path / "people.json"
    path.write_text(json.dumps({"ana_laptop": "Ana", "Bo": "Bo B"}), encoding="utf-8")
    people = load_people(path)

    assert owner_name("Ana_Laptop", people) == "Ana"
    assert owner_name(" Bo ", people) == "Bo B"
    assert owner_name("Cy", people) == "Cy"


def test_no_people_map_names_people_as_they_were_heard(tmp_path: Path) -> None:
    assert load_people(tmp_path / "people.json") == {}


def test_a_bad_people_map_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "people.json"
    path.write_text(json.dumps({"Ana": 3}), encoding="utf-8")

    with pytest.raises(SheetError, match="must map each speaker's name"):
        load_people(path)
