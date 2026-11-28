"""The final pass after a live meeting: match its triggers to the live ones.

The whole-file transcription is more accurate than the live chunks, so the
final pass finds its triggers again. Each is matched to a live trigger by
speaker and time, and keeps the live number, so its request and its issue
carry on rather than being opened twice. A trigger the live pass missed
takes the next free number. A live trigger the final pass does not find is
kept, because an issue may already exist for it.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kaiku.detect.check import request_path
from kaiku.detect.trigger import Trigger
from kaiku.live.listener import LIVE_TRIGGERS

# A final trigger within this of a live one by the same speaker is the same request.
MATCH_SECONDS = 5.0

# What a published request must keep, whatever Claude rewrites.
PUBLISHED_KEYS = ("issue", "issue_url", "published_hash")


@dataclass(frozen=True)
class Numbered:
    number: int
    trigger: Trigger
    live: bool  # matched to, or kept from, the live pass
    found: bool  # found again by the final pass


def live_triggers(folder: Path) -> list[dict[str, Any]]:
    """The live pass's triggers, or none if the meeting was not live."""
    path = folder / "live" / LIVE_TRIGGERS
    if not path.is_file():
        return []

    entries: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))

    return entries


def match_live(found: Sequence[Trigger], live: Sequence[dict[str, Any]]) -> list[Numbered]:
    """Number the final pass's triggers, keeping the live numbers, in time order."""
    unmatched = {int(entry["number"]): entry for entry in live}
    numbered: list[Numbered] = []
    missed: list[Trigger] = []

    for trigger in found:
        match = None
        for number, entry in sorted(unmatched.items()):
            close = abs(float(entry["at"]) - trigger.at) <= MATCH_SECONDS
            same_kind = entry.get("kind", "issue") == trigger.kind
            if entry["speaker"] == trigger.speaker and close and same_kind:
                match = number
                break

        if match is None:
            missed.append(trigger)
            continue

        del unmatched[match]
        numbered.append(Numbered(match, trigger, live=True, found=True))

    for number, entry in unmatched.items():
        kept = Trigger(
            speaker=entry["speaker"],
            at=float(entry["at"]),
            heard=entry["heard"],
            kind=entry.get("kind", "issue"),
        )
        numbered.append(Numbered(number, kept, live=True, found=False))

    next_number = max((int(entry["number"]) for entry in live), default=0) + 1
    for trigger in missed:
        numbered.append(Numbered(next_number, trigger, live=False, found=True))
        next_number += 1

    numbered.sort(key=lambda item: item.trigger.at)

    return numbered


def published_parts(folder: Path, numbers: Sequence[int]) -> dict[int, dict[str, Any]]:
    """Each request's issue number and hash, before Claude rewrites the requests."""
    parts: dict[int, dict[str, Any]] = {}

    for number in numbers:
        path = request_path(folder, number)
        if not path.is_file():
            continue

        request = json.loads(path.read_text(encoding="utf-8"))
        kept = {key: request[key] for key in PUBLISHED_KEYS if key in request}
        if kept:
            parts[number] = kept

    return parts


def restore_published(folder: Path, parts: dict[int, dict[str, Any]]) -> None:
    """Put back any issue number or hash Claude dropped, so no issue is opened twice."""
    for number, kept in parts.items():
        path = request_path(folder, number)
        request = json.loads(path.read_text(encoding="utf-8"))
        if all(request.get(key) == value for key, value in kept.items()):
            continue

        request.update(kept)
        path.write_text(json.dumps(request, indent=1), encoding="utf-8")
