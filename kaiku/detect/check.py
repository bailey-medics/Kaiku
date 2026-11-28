"""Check the requests Claude wrote against the shape procedure.md sets."""

import json
from pathlib import Path
from typing import Any

from kaiku.detect.requests import TRIGGERS_FILE
from kaiku.frames import Box

# A crop is widened to at least this, so it is never a few unreadable pixels.
MIN_CROP_WIDTH = 480
MIN_CROP_HEIGHT = 320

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


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def widen(box: Box, frame: tuple[int, int]) -> Box:
    """Grow a small box about its centre to the minimum size, kept inside the frame."""
    frame_width, frame_height = frame
    width = min(max(box.width, MIN_CROP_WIDTH), frame_width)
    height = min(max(box.height, MIN_CROP_HEIGHT), frame_height)

    centre_x = box.x + box.width / 2
    centre_y = box.y + box.height / 2
    x = min(max(round(centre_x - width / 2), 0), frame_width - width)
    y = min(max(round(centre_y - height / 2), 0), frame_height - height)

    return Box(x=x, y=y, width=width, height=height)


def check_crop(name: str, crop: Any, frame: tuple[int, int] | None) -> Box | None:
    """The request's crop as a box inside the frame, widened, or None for no crop."""
    if crop is None:
        return None

    if frame is None:
        raise CheckError(f"{name}: crop must be null, because no screen was shared.")

    keys = ("x", "y", "width", "height")
    if not isinstance(crop, dict) or not all(_whole(crop.get(key)) for key in keys):
        raise CheckError(f"{name}: crop must hold whole numbers x, y, width and height.")

    box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
    frame_width, frame_height = frame
    inside = (
        box.x >= 0
        and box.y >= 0
        and box.width > 0
        and box.height > 0
        and box.x + box.width <= frame_width
        and box.y + box.height <= frame_height
    )
    if not inside:
        raise CheckError(f"{name}: crop must lie inside the {frame_width} by {frame_height} frame.")

    return widen(box, frame)


def check_request(path: Path, number: int, frame: tuple[int, int] | None = None) -> dict[str, Any]:
    """Read one request, or raise CheckError naming what is wrong.

    A crop that is good but small is widened and written back to the file.
    """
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

    box = check_crop(name, data.get("crop"), frame)
    if box is not None:
        widened = {"x": box.x, "y": box.y, "width": box.width, "height": box.height}
        if data["crop"] != widened:
            data["crop"] = widened
            path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    return data


def _frame(trigger: dict[str, Any]) -> tuple[int, int] | None:
    size = trigger.get("frame_size")

    return (int(size[0]), int(size[1])) if size else None


def check_live_request(folder: Path, number: int) -> dict[str, Any]:
    """Check the one request Claude wrote during the meeting, against live/triggers.json."""
    triggers_file = folder / "live" / TRIGGERS_FILE
    if not triggers_file.is_file():
        raise CheckError(f"{folder} has no live/{TRIGGERS_FILE}.")

    triggers = json.loads(triggers_file.read_text(encoding="utf-8"))
    for trigger in triggers:
        if trigger["number"] == number:
            return check_request(request_path(folder, number), number, _frame(trigger))

    raise CheckError(f"live/{TRIGGERS_FILE} has no request {number}.")


def check_meeting(folder: Path) -> list[dict[str, Any]]:
    """Check there is a good request for every "Kaiku issue" in triggers.json."""
    triggers_file = folder / TRIGGERS_FILE
    if not triggers_file.is_file():
        raise CheckError(f"{folder} has no {TRIGGERS_FILE}. Run kaiku process first.")

    triggers = json.loads(triggers_file.read_text(encoding="utf-8"))
    requests: list[dict[str, Any]] = []

    # A business meeting's actions are checked by kaiku.business instead.
    for trigger in triggers:
        if trigger.get("kind", "issue") != "issue":
            continue
        number = trigger["number"]
        requests.append(check_request(request_path(folder, number), number, _frame(trigger)))

    return requests
