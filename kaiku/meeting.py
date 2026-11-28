"""A meeting folder: meeting.json and the media files it names.

    {
      "date": "2026-12-04",
      "participants": [
        {"name": "Mark", "audio": "mark.webm", "started_at": "2026-12-04T14:00:03.120Z"}
      ],
      "screen": {"video": "screen.webm", "started_at": "2026-12-04T14:00:05.900Z"}
    }

Each start time must carry a timezone, because the files are lined up by them.
A meeting with no screen share leaves "screen" out, or sets it to null.
"purpose" is "dev" or "business", and a meeting recorded before purposes
existed has none, so it reads as "dev".
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from kaiku.settings import PURPOSES, Purpose

MANIFEST = "meeting.json"


class MeetingError(Exception):
    """The meeting folder is not usable. The message names the field or file."""


@dataclass(frozen=True)
class Participant:
    name: str
    audio: Path
    started_at: datetime


@dataclass(frozen=True)
class Screen:
    video: Path
    started_at: datetime


@dataclass(frozen=True)
class Meeting:
    folder: Path
    date: date
    participants: tuple[Participant, ...]
    screen: Screen | None
    purpose: Purpose = "dev"


def _field(data: dict[str, Any], key: str, where: str) -> Any:
    if key not in data or data[key] in (None, ""):
        raise MeetingError(f"{where}: {key} is missing.")

    return data[key]


def _text(data: dict[str, Any], key: str, where: str) -> str:
    value = _field(data, key, where)
    if not isinstance(value, str):
        raise MeetingError(f"{where}: {key} must be text.")

    return value


def _start(data: dict[str, Any], where: str) -> datetime:
    raw = _text(data, "started_at", where)

    try:
        started = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise MeetingError(f"{where}: started_at {raw!r} is not a date and time.") from None

    if started.tzinfo is None:
        raise MeetingError(f"{where}: started_at {raw!r} has no timezone.")

    return started


def _media(folder: Path, data: dict[str, Any], key: str, where: str) -> Path:
    path = folder / _text(data, key, where)
    if not path.is_file():
        raise MeetingError(f"{where}: {key} file {path.name} is not in the folder.")

    return path


def _purpose(value: Any) -> Purpose:
    for purpose in PURPOSES:
        if value == purpose:
            return purpose

    allowed = " or ".join(PURPOSES)
    raise MeetingError(f"{MANIFEST}: purpose must be {allowed}, not {value!r}.")


def load_meeting(folder: Path) -> Meeting:
    """Read and check a meeting folder."""
    manifest = folder / MANIFEST
    if not manifest.is_file():
        raise MeetingError(f"{folder} has no {MANIFEST}.")

    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise MeetingError(f"{MANIFEST} is not valid JSON: {error}.") from None

    if not isinstance(data, dict):
        raise MeetingError(f"{MANIFEST} must hold an object.")

    try:
        day = date.fromisoformat(_text(data, "date", MANIFEST))
    except ValueError:
        raise MeetingError(f"{MANIFEST}: date must be YYYY-MM-DD.") from None

    people = _field(data, "participants", MANIFEST)
    if not isinstance(people, list) or not people:
        raise MeetingError(f"{MANIFEST}: participants must list at least one person.")

    participants: list[Participant] = []
    for number, person in enumerate(people, start=1):
        where = f"participant {number}"
        if not isinstance(person, dict):
            raise MeetingError(f"{where} must be an object.")

        participants.append(
            Participant(
                name=_text(person, "name", where),
                audio=_media(folder, person, "audio", where),
                started_at=_start(person, where),
            )
        )

    screen: Screen | None = None
    screen_data = data.get("screen")
    if screen_data is not None:
        if not isinstance(screen_data, dict):
            raise MeetingError(f"{MANIFEST}: screen must be an object.")

        screen = Screen(
            video=_media(folder, screen_data, "video", "screen"),
            started_at=_start(screen_data, "screen"),
        )

    purpose = _purpose(data.get("purpose", "dev"))

    return Meeting(
        folder=folder,
        date=day,
        participants=tuple(participants),
        screen=screen,
        purpose=purpose,
    )
