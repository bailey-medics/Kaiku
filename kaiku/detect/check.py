"""Check the requests Claude wrote against the shape procedure.md sets."""

import json
from pathlib import Path
from typing import Any

from kaiku.detect.requests import TRIGGERS_FILE

TEXT_FIELDS = (
    "title",
    "summary",
    "raised_by",
    "page",
    "element",
    "seen",
    "file",
    "component",
    "reason",
)


class CheckError(Exception):
    """A request is missing or malformed. The message names the file and field."""


def request_path(folder: Path, number: int) -> Path:
    return folder / "requests" / f"{number}.json"


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def check_request(path: Path, number: int) -> dict[str, Any]:
    """Read one request, or raise CheckError naming what is wrong."""
    name = f"requests/{path.name}"
    if not path.is_file():
        raise CheckError(f"{name} is missing.")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CheckError(f"{name} is not valid JSON: {error}.") from None

    if not isinstance(data, dict):
        raise CheckError(f"{name} must hold an object.")

    if data.get("number") != number:
        raise CheckError(f"{name}: number must be {number}.")

    for field in TEXT_FIELDS:
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CheckError(f"{name}: {field} must be non-empty text.")

    for field in ("at", "ends_at"):
        if not _number(data.get(field)):
            raise CheckError(f"{name}: {field} must be a number of seconds.")

    if data["ends_at"] < data["at"]:
        raise CheckError(f"{name}: ends_at must not be before at.")

    lines = data.get("transcript")
    if not isinstance(lines, list) or not lines:
        raise CheckError(f"{name}: transcript must list at least one line.")

    for i, line in enumerate(lines, start=1):
        good = (
            isinstance(line, dict)
            and isinstance(line.get("speaker"), str)
            and isinstance(line.get("text"), str)
            and _number(line.get("at"))
        )
        if not good:
            raise CheckError(f"{name}: transcript line {i} needs speaker, at and text.")

    return data


def check_meeting(folder: Path) -> list[dict[str, Any]]:
    """Check there is a good request for every trigger in triggers.json."""
    triggers_file = folder / TRIGGERS_FILE
    if not triggers_file.is_file():
        raise CheckError(f"{folder} has no {TRIGGERS_FILE}. Run kaiku process first.")

    triggers = json.loads(triggers_file.read_text(encoding="utf-8"))

    return [check_request(request_path(folder, t["number"]), t["number"]) for t in triggers]
