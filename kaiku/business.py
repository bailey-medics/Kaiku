"""Business meetings: their actions and ticks, checked and written to the sheet.

Before the handover, the sheet's open actions are written to
actions-open.json. Claude, following procedure-business.md, writes
actions/<n>.json for each "Kaiku action" and ticks.json for what was done.
kaiku check makes sure each tick names an open action and quotes the
transcript word for word, then the publisher writes the sheet. Each action
keeps the row ID it was given, and each tick is marked applied, so a
second run changes nothing.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Literal

from kaiku.detect.check import CheckError, check_crop
from kaiku.detect.requests import TRIGGERS_FILE
from kaiku.frames import crop_path
from kaiku.meeting import Meeting
from kaiku.sheet import Action, Sheet, Uploader, owner_name
from kaiku.transcribe.whisper import load_transcript

OPEN_ACTIONS = "actions-open.json"
TICKS = "ticks.json"
CHANGES = "sheet-changes.md"

ACTION_TEXT = ("action", "owner", "raised_by")
TickStatus = Literal["done", "unsure"]


class BusinessError(Exception):
    """An action or tick is missing or malformed. The message names the file and field."""


def action_path(folder: Path, number: int) -> Path:
    return folder / "actions" / f"{number}.json"


def spoken_day(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def business_triggers(folder: Path) -> list[dict[str, Any]]:
    """The triggers Claude handles with procedure-business.md: actions and done."""
    triggers: list[dict[str, Any]] = json.loads((folder / TRIGGERS_FILE).read_text("utf-8"))

    return [t for t in triggers if t.get("kind") in ("action", "done")]


def write_open_actions(folder: Path, actions: Sequence[Action]) -> Path:
    """Write the sheet's open actions for Claude to review against the meeting."""
    path = folder / OPEN_ACTIONS
    path.write_text(json.dumps([asdict(a) for a in actions], indent=1), encoding="utf-8")

    return path


def _words(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^a-z0-9']", "", part.lower()) for part in text.split()) if w]


def spoken_words(folder: Path) -> list[list[str]]:
    """Each speaker's words in order, for checking quotes against what was said."""
    speakers: list[list[str]] = []

    for path in sorted((folder / "transcripts").glob("*.json")):
        transcript = load_transcript(path)
        speakers.append(_words(" ".join(word.text for word in transcript.words)))

    return speakers


def said_word_for_word(quote: str, speakers: Sequence[Sequence[str]]) -> bool:
    """Whether the quote's words run together, in order, in one speaker's words."""
    wanted = _words(quote)
    if not wanted:
        return False

    for words in speakers:
        for i in range(len(words) - len(wanted) + 1):
            if list(words[i : i + len(wanted)]) == wanted:
                return True

    return False


def _text(data: dict[str, Any], field: str, name: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise BusinessError(f"{name}: {field} must be non-empty text.")

    return value


def check_action(
    folder: Path, number: int, people: dict[str, str], frame: tuple[int, int] | None = None
) -> dict[str, Any]:
    name = f"actions/{number}.json"
    path = action_path(folder, number)
    if not path.is_file():
        raise BusinessError(f"{name} is missing.")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise BusinessError(f"{name} is not valid JSON: {error}.") from None

    if not isinstance(data, dict) or data.get("number") != number:
        raise BusinessError(f"{name} must hold an object whose number is {number}.")

    for field in ACTION_TEXT:
        _text(data, field, name)

    if not isinstance(data.get("due", ""), str):
        raise BusinessError(f"{name}: due must be text, or empty when no date was said.")

    owner = data["owner"].strip()
    known = {n.casefold() for n in [*people, *people.values()]}
    if people and owner != "unknown" and owner.casefold() not in known:
        raise BusinessError(f"{name}: owner {owner!r} is not in the people map, or 'unknown'.")

    lines = data.get("transcript")
    if not isinstance(lines, list) or not lines:
        raise BusinessError(f"{name}: transcript must list at least one line.")

    try:
        box = check_crop(name, data.get("crop"), frame)
    except CheckError as error:
        raise BusinessError(str(error)) from None

    if box is not None:
        widened = {"x": box.x, "y": box.y, "width": box.width, "height": box.height}
        if data["crop"] != widened:
            data["crop"] = widened
            _save(path, data)

    return data


def check_ticks(folder: Path, open_ids: set[str]) -> list[dict[str, Any]]:
    path = folder / TICKS
    if not path.is_file():
        return []

    try:
        ticks = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise BusinessError(f"{TICKS} is not valid JSON: {error}.") from None

    if not isinstance(ticks, list):
        raise BusinessError(f"{TICKS} must hold a list.")

    speakers = spoken_words(folder)
    for i, tick in enumerate(ticks, start=1):
        where = f"{TICKS} entry {i}"
        if not isinstance(tick, dict):
            raise BusinessError(f"{where} must be an object.")

        # Already written to the sheet during the meeting: it was checked then.
        if tick.get("applied"):
            continue

        if str(tick.get("id")) not in open_ids:
            raise BusinessError(f"{where}: id {tick.get('id')!r} is not an open action.")

        if tick.get("status") not in ("done", "unsure"):
            raise BusinessError(f"{where}: status must be done or unsure.")

        quote = _text(tick, "quote", where)
        if not said_word_for_word(quote, speakers):
            raise BusinessError(f"{where}: the quote {quote!r} is not in the transcript.")

    return ticks


def check_business(
    folder: Path, people: dict[str, str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check every action Claude wrote, and every tick."""
    open_file = folder / OPEN_ACTIONS
    if not open_file.is_file():
        raise BusinessError(f"{folder} has no {OPEN_ACTIONS}. Run kaiku process first.")

    open_ids = {str(a["id"]) for a in json.loads(open_file.read_text(encoding="utf-8"))}
    actions: list[dict[str, Any]] = []
    for trigger in business_triggers(folder):
        if trigger["kind"] != "action":
            continue

        size = trigger.get("frame_size")
        frame = (int(size[0]), int(size[1])) if size else None
        actions.append(check_action(folder, int(trigger["number"]), people, frame))

    return actions, check_ticks(folder, open_ids)


def _save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def live_open_ids(folder: Path) -> set[str]:
    """During a live meeting: the actions open when it began, and those added in it."""
    open_file = folder / OPEN_ACTIONS
    if not open_file.is_file():
        raise BusinessError(f"{folder} has no {OPEN_ACTIONS}. It is written when the join starts.")

    ids = {str(a["id"]) for a in json.loads(open_file.read_text(encoding="utf-8"))}
    for path in sorted((folder / "actions").glob("*.json")):
        row_id = json.loads(path.read_text(encoding="utf-8")).get("row_id")
        if row_id:
            ids.add(str(row_id))

    return ids


def check_live_business(folder: Path, number: int, people: dict[str, str]) -> None:
    """Check the one action or tick Claude wrote during the meeting."""
    path = folder / "live" / TRIGGERS_FILE
    entries: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    entry = next((e for e in entries if e["number"] == number), None)
    if entry is None:
        raise BusinessError(f"live/{TRIGGERS_FILE} has no trigger {number}.")

    if entry.get("kind") == "action":
        size = entry.get("frame_size")
        frame = (int(size[0]), int(size[1])) if size else None
        check_action(folder, number, people, frame)
        return

    check_ticks(folder, live_open_ids(folder))


# What a published action or applied tick must keep, whatever Claude rewrites.
ACTION_KEYS = ("row_id", "published")


def published_business(folder: Path) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """Each action's row ID, and the ticks applied, before Claude rewrites them."""
    actions: dict[int, dict[str, Any]] = {}
    for path in sorted((folder / "actions").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        kept = {key: data[key] for key in ACTION_KEYS if key in data}
        if kept and isinstance(data.get("number"), int):
            actions[data["number"]] = kept

    ticks_path = folder / TICKS
    ticks = json.loads(ticks_path.read_text(encoding="utf-8")) if ticks_path.is_file() else []

    return actions, [t for t in ticks if t.get("applied")]


def restore_business(
    folder: Path, actions: dict[int, dict[str, Any]], applied: list[dict[str, Any]]
) -> None:
    """Put back row IDs Claude dropped, and mark ticks already applied, so none happen twice."""
    for number, kept in actions.items():
        path = action_path(folder, number)
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if any(data.get(key) != value for key, value in kept.items()):
            data.update(kept)
            _save(path, data)

    ticks_path = folder / TICKS
    if not ticks_path.is_file():
        return

    done_before = {(str(t["id"]), t["status"]) for t in applied}
    ticks = json.loads(ticks_path.read_text(encoding="utf-8"))
    for tick in ticks:
        if (str(tick.get("id")), tick.get("status")) in done_before:
            tick["applied"] = True
    _save(ticks_path, ticks)


def publish_business(
    meeting: Meeting,
    sheet: Sheet | None,
    people: dict[str, str],
    *,
    uploader: Uploader | None,
    dry_run: bool,
    triggers: Sequence[dict[str, Any]] | None = None,
) -> list[str]:
    """Add each new action to the sheet and apply each tick, or list them if dry_run.

    An action already in the sheet whose words, owner or due date changed,
    as at the final pass after a live meeting, has its row rewritten.
    """
    folder = meeting.folder
    day = spoken_day(meeting.date)
    changes: list[str] = []

    for trigger in triggers if triggers is not None else business_triggers(folder):
        if trigger["kind"] != "action":
            continue

        number = int(trigger["number"])
        path = action_path(folder, number)
        data = json.loads(path.read_text(encoding="utf-8"))
        owner = owner_name(data["owner"], people)
        wanted = {
            "action": data["action"].strip(),
            "owner": owner,
            "due": str(data.get("due", "")).strip(),
        }

        if "row_id" in data:
            if data.get("published", wanted) == wanted or dry_run:
                continue
            if sheet is None:
                raise BusinessError("the sheet is not set up, so actions cannot be updated.")
            sheet.update_action(str(data["row_id"]), **wanted)
            data["published"] = wanted
            _save(path, data)
            changes.append(f"- **Updated {data['row_id']}:** {wanted['action']}, for {owner}.")
            continue

        crop = crop_path(meeting, number)
        has_picture = bool(data.get("crop")) and crop.is_file()

        if dry_run:
            picture = f", with the screenshot {crop}" if has_picture else ""
            changes.append(f"- **Add:** {data['action']}, for {owner}{picture}.")
            continue

        if sheet is None:
            raise BusinessError("the sheet is not set up, so actions cannot be added.")

        link = ""
        if has_picture and uploader is not None:
            link = uploader.upload(crop, f"{folder.name}-{number}.png")

        added = sheet.append(
            Action(
                id="",
                action=data["action"].strip(),
                owner=owner,
                due=str(data.get("due", "")).strip(),
                status="Open",
                raised_on=day,
                raised_by=data["raised_by"].strip(),
                done_on="",
                evidence="",
                meeting=folder.name,
                screenshot=link,
            )
        )
        data["row_id"] = added.id
        data["published"] = wanted
        _save(path, data)
        changes.append(f"- **Added {added.id}:** {added.action}, for {owner}.")

    ticks_path = folder / TICKS
    ticks: list[dict[str, Any]] = (
        json.loads(ticks_path.read_text(encoding="utf-8")) if ticks_path.is_file() else []
    )
    for tick in ticks:
        if tick.get("applied"):
            continue

        action_id = str(tick["id"])
        quote = tick["quote"].strip()
        status: TickStatus = tick["status"]

        if dry_run:
            verb = "Tick" if status == "done" else "Note on"
            changes.append(f'- **{verb} {action_id}:** "{quote}"')
            continue

        if sheet is None:
            raise BusinessError("the sheet is not set up, so actions cannot be ticked.")

        if status == "done":
            sheet.tick(action_id, day, f'"{quote}"')
            changes.append(f'- **Ticked {action_id}:** "{quote}"')
        else:
            sheet.add_note(action_id, f'Unsure on {day}: "{quote}"')
            changes.append(f'- **Noted on {action_id}:** "{quote}"')

        tick["applied"] = True
        _save(ticks_path, ticks)

    if dry_run:
        lines = changes or ["- Nothing to change."]
        (folder / CHANGES).write_text(
            "# Sheet changes\n\n" + "\n".join(lines) + "\n", encoding="utf-8"
        )

    return changes
