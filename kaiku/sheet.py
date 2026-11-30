"""The business meetings' Google Sheet: the one place Kaiku reads and writes it.

Kaiku signs in with a Google service account, whose key file lives outside
the repository, and the sheet is shared with that account's email as an
editor. There is one row per action, under a header row, in COLUMNS order.
People may change a row's Status by hand between meetings, so the sheet is
read fresh each time and is the record of what is open.
"""

import json
from collections.abc import Sequence
from dataclasses import astuple, dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol, get_args

from gspread.utils import ValidationConditionType

from kaiku.settings import Settings

COLUMNS = (
    "ID",
    "Action",
    "Owner",
    "Due",
    "Status",
    "Raised on",
    "Raised by",
    "Done on",
    "Evidence",
    "Meeting",
    "Screenshot",
)

Status = Literal["Open", "Done", "Dropped"]
STATUSES: tuple[Status, ...] = get_args(Status)

# The Status dropdown covers this many rows below the header.
VALIDATED_ROWS = 2000


class SheetError(Exception):
    """The sheet could not be read or written. The message says why."""


class Worksheet(Protocol):
    """The parts of a gspread worksheet Kaiku uses."""

    def get_all_values(self) -> object: ...

    def append_row(self, values: Sequence[str | int | float]) -> object: ...

    def update(self, values: Any, range_name: str | None = None, raw: bool = True) -> object: ...

    def add_validation(
        self,
        range: str,
        condition_type: ValidationConditionType,
        values: Any,
        inputMessage: str | None = None,
        strict: bool = False,
        showCustomUi: bool = False,
    ) -> object: ...


@dataclass(frozen=True)
class Action:
    """One row of the sheet, in COLUMNS order."""

    id: str
    action: str
    owner: str
    due: str
    status: Status
    raised_on: str
    raised_by: str
    done_on: str
    evidence: str
    meeting: str
    screenshot: str

    def row(self) -> list[str]:
        return [str(value) for value in astuple(self)]


def _status(value: str, row: int) -> Status:
    for status in STATUSES:
        if value.strip().lower() == status.lower():
            return status

    raise SheetError(f"row {row}: Status must be Open, Done or Dropped, not {value!r}.")


def _rows(worksheet: Worksheet) -> list[list[str]]:
    values = worksheet.get_all_values()
    if not isinstance(values, list):
        raise SheetError("the sheet did not return rows.")

    rows: list[list[str]] = []
    for row in values:
        if not isinstance(row, list):
            raise SheetError("the sheet returned a row that is not a list.")
        rows.append([str(cell) for cell in row])

    return rows


def header_differences(header: Sequence[str]) -> list[str]:
    """What is wrong with a header row, one line each, or nothing if it is right."""
    found = [cell.strip() for cell in header]
    differences: list[str] = []

    for i, expected in enumerate(COLUMNS):
        letter = chr(ord("A") + i)
        heard = found[i] if i < len(found) else ""
        if heard != expected:
            differences.append(f"column {letter} should be {expected!r}, not {heard!r}")

    extra = [cell for cell in found[len(COLUMNS) :] if cell]
    if extra:
        differences.append(f"columns after {COLUMNS[-1]!r} should be empty, not {extra}")

    return differences


@dataclass
class Sheet:
    worksheet: Worksheet

    def _check_header(self, rows: list[list[str]]) -> None:
        if not rows:
            raise SheetError("the sheet is empty. Run kaiku sheet-check to set it up.")

        differences = header_differences(rows[0])
        if differences:
            raise SheetError(f"the header is not as expected: {'; '.join(differences)}.")

    def actions(self) -> list[Action]:
        """Every action row, skipping blank rows."""
        rows = _rows(self.worksheet)
        self._check_header(rows)
        actions: list[Action] = []

        for number, row in enumerate(rows[1:], start=2):
            cells = (row + [""] * len(COLUMNS))[: len(COLUMNS)]
            if not any(cell.strip() for cell in cells):
                continue

            actions.append(
                Action(
                    id=cells[0].strip(),
                    action=cells[1],
                    owner=cells[2],
                    due=cells[3],
                    status=_status(cells[4], number),
                    raised_on=cells[5],
                    raised_by=cells[6],
                    done_on=cells[7],
                    evidence=cells[8],
                    meeting=cells[9],
                    screenshot=cells[10],
                )
            )

        return actions

    def open_actions(self) -> list[Action]:
        return [action for action in self.actions() if action.status == "Open"]

    def next_id(self) -> str:
        """One more than the highest numeric ID so far."""
        numbers = [int(a.id) for a in self.actions() if a.id.isdigit()]

        return str(max(numbers, default=0) + 1)

    def append(self, action: Action) -> Action:
        """Add an action as a new row, with the next ID if it has none."""
        if not action.id:
            action = replace(action, id=self.next_id())

        self.worksheet.append_row(action.row())

        return action

    def _row_of(self, action_id: str) -> int:
        rows = _rows(self.worksheet)
        self._check_header(rows)

        for number, row in enumerate(rows[1:], start=2):
            if row and row[0].strip() == action_id:
                return number

        raise SheetError(f"there is no action with ID {action_id!r}.")

    def _write(self, row: int, column: str, value: str) -> None:
        """Write one cell as plain text. gspread's update_cell would run a formula."""
        letter = chr(ord("A") + COLUMNS.index(column))
        self.worksheet.update([[value]], f"{letter}{row}", raw=True)

    def _set(self, action_id: str, column: str, value: str) -> None:
        self._write(self._row_of(action_id), column, value)

    def tick(self, action_id: str, done_on: str, evidence: str) -> None:
        """Mark an action Done, with the day and the quote that shows it."""
        self._set(action_id, "Status", "Done")
        self._set(action_id, "Done on", done_on)
        self._set(action_id, "Evidence", evidence)

    def update_action(self, action_id: str, action: str, owner: str, due: str) -> None:
        """Rewrite an action's words, owner and due date, as after the final pass."""
        self._set(action_id, "Action", action)
        self._set(action_id, "Owner", owner)
        self._set(action_id, "Due", due)

    def add_note(self, action_id: str, note: str) -> None:
        """Add a note to an action's Evidence, leaving its Status alone."""
        row = self._row_of(action_id)
        current = _rows(self.worksheet)[row - 1]
        column = COLUMNS.index("Evidence")
        existing = current[column] if column < len(current) else ""
        text = f"{existing}\n{note}" if existing.strip() else note
        self._write(row, "Evidence", text)


def set_up(worksheet: Worksheet) -> list[str]:
    """Write the header and Status dropdown into an empty sheet, or check a set-up one.

    Returns what is wrong with a sheet already set up, or nothing.
    """
    rows = _rows(worksheet)
    filled = [row for row in rows if any(cell.strip() for cell in row)]

    if not filled:
        last = chr(ord("A") + len(COLUMNS) - 1)
        worksheet.update([list(COLUMNS)], f"A1:{last}1")
        status = chr(ord("A") + COLUMNS.index("Status"))
        worksheet.add_validation(
            f"{status}2:{status}{VALIDATED_ROWS}",
            ValidationConditionType.one_of_list,
            list(STATUSES),
            strict=True,
            showCustomUi=True,
        )
        return []

    return header_differences(rows[0])


def open_sheet(settings: Settings) -> Sheet:
    """Sign in with the service account and open the sheet in KAIKU_SHEET_ID."""
    import gspread
    from google.auth.exceptions import GoogleAuthError

    if not settings.sheet_id:
        raise SheetError("KAIKU_SHEET_ID is not set. Add the sheet's ID to .env.")

    if not settings.google_key.is_file():
        raise SheetError(f"the service account key {settings.google_key} does not exist.")

    try:
        client = gspread.service_account(filename=settings.google_key)
        worksheet = client.open_by_key(settings.sheet_id).sheet1
    except (gspread.exceptions.GSpreadException, GoogleAuthError, ValueError) as error:
        raise SheetError(f"could not open the sheet: {error}") from None

    return Sheet(worksheet)


DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"


class Uploader(Protocol):
    def upload(self, path: Path, name: str) -> str: ...


@dataclass
class DriveUploader:
    """Uploads a screenshot to the Drive folder in KAIKU_DRIVE_FOLDER_ID.

    The folder is on a shared drive, because a service account has no Drive
    storage of its own, so every call says it supports all drives.
    """

    key: Path
    folder_id: str

    def upload(self, path: Path, name: str) -> str:
        """Upload a PNG and return a link to it."""
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.service_account import Credentials
        from requests import RequestException

        metadata = {"name": name, "parents": [self.folder_id]}
        boundary = "kaiku-screenshot"
        body = (
            (
                f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                f"{json.dumps(metadata)}\r\n--{boundary}\r\nContent-Type: image/png\r\n\r\n"
            ).encode()
            + path.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )

        try:
            credentials = Credentials.from_service_account_file(  # type: ignore[no-untyped-call]
                str(self.key), scopes=[DRIVE_SCOPE]
            )
            session = AuthorizedSession(credentials)  # type: ignore[no-untyped-call]
            response = session.post(
                DRIVE_UPLOAD,
                params={"uploadType": "multipart", "supportsAllDrives": "true", "fields": "id"},
                data=body,
                headers={"Content-Type": f"multipart/related; boundary={boundary}"},
                timeout=60,
            )
        except (GoogleAuthError, RequestException, OSError, ValueError) as error:
            raise SheetError(f"could not upload {path.name} to Drive: {error}") from None

        if response.status_code != 200:
            raise SheetError(f"Drive refused {path.name}: {response.status_code} {response.text}")

        file_id = response.json().get("id")
        if not isinstance(file_id, str):
            raise SheetError(f"Drive did not say where {path.name} went.")

        return f"https://drive.google.com/file/d/{file_id}/view"


def drive_uploader(settings: Settings) -> DriveUploader | None:
    """The uploader for KAIKU_DRIVE_FOLDER_ID, or None when no folder is set."""
    if not settings.drive_folder_id:
        return None

    return DriveUploader(key=settings.google_key, folder_id=settings.drive_folder_id)


def load_people(path: Path) -> dict[str, str]:
    """The map of each speaker's name in the call to their name in the sheet."""
    if not path.is_file():
        return {}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SheetError(f"{path.name} is not valid JSON: {error}.") from None

    good = isinstance(data, dict) and all(
        isinstance(key, str) and isinstance(value, str) for key, value in data.items()
    )
    if not good:
        raise SheetError(f"{path.name} must map each speaker's name to a name, as text.")

    return dict(data)


def owner_name(name: str, people: dict[str, str]) -> str:
    """The name to write in the sheet for someone named in the call."""
    for speaker, written in people.items():
        if speaker.casefold() == name.strip().casefold():
            return written

    return name.strip()
