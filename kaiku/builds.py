"""Each user story's build, and the record handed over with it.

builds.json, in the meeting folder, has one build for each story, under the
story's own number. It is written once the stories' final pass has been
checked, never during a call. What it already says about a story is kept
when the meeting is processed again, so a build is never sent twice.

A build handed to a worktree also has a build.json, in a folder named after
its id, outside every repository. That holds no story text, only paths.
"""

import json
import os
import re
from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Literal, get_args

from kaiku.stories import read_stories

BUILDS_FILE = "builds.json"
RECORD_FILE = "build.json"

# The ids scripts/worktree/start_build.py in mark-house-style allows.
BUILD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,31}")

# accepted: it may be built, and nothing has been tried yet.
# refused: it may not be built, and the reason says why.
# reserved: it has an id, and a worktree or is getting one. Nothing was sent.
# waiting: a person is needed first. Nothing was sent.
# started: it was sent, or may have been, so it is never sent again.
# failed: something went wrong. Nothing was sent.
BuildState = Literal["accepted", "refused", "reserved", "waiting", "started", "failed"]
BUILD_STATES: tuple[BuildState, ...] = get_args(BuildState)

NOT_RECOGNISED = "the repository named was not recognised"
NOT_APPROVED = "the repository is no longer approved"
NOT_ALLOWED = "whoever started it is not allowed to start a story"


class BuildError(Exception):
    """A build cannot go ahead. The message says why, with nothing from its story."""


@dataclass(frozen=True)
class Build:
    """One story's build, as builds.json holds it."""

    story: int
    at: float
    started_by: str
    repository: str | None
    state: BuildState
    reason: str = ""
    id: str = ""
    worktree: str = ""
    reservation: str = ""


@dataclass(frozen=True)
class BuildRecord:
    """What is handed over with a build, all as text. The paths are absolute."""

    id: str
    date: str
    repository: str
    checkout: str
    worktree: str
    reservation: str
    meeting: str
    story: str


def builds_root() -> Path:
    """Where each build's folder is kept, outside every repository."""
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")

    return base / "kaiku" / "builds"


def _as_build(entry: Any) -> Build:
    build = Build(**entry)
    if build.state not in BUILD_STATES or type(build.story) is not int:
        raise ValueError(f"story {build.story} is {build.state}")

    return build


def read_builds(folder: Path) -> list[Build]:
    """The builds recorded for a meeting. An unreadable file is an error, never none."""
    path = folder / BUILDS_FILE
    if not os.path.lexists(path):
        return []

    try:
        entries = json.loads(path.read_text(encoding="utf-8"))["builds"]
        return [_as_build(entry) for entry in entries]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise BuildError(f"{BUILDS_FILE} could not be read: {error}") from None


def write_builds(folder: Path, builds: Sequence[Build]) -> None:
    """Replace builds.json whole, so it is never left half written."""
    path = folder / BUILDS_FILE
    new = path.with_suffix(".new")
    content = {"builds": [asdict(build) for build in builds]}
    new.write_text(json.dumps(content, indent=1), encoding="utf-8")
    new.replace(path)


def why_refused(
    started_by: str,
    repository: str | None,
    builders: Collection[str],
    approved: Collection[str],
) -> str:
    """Why a story may not be built, or nothing when it may."""
    if started_by not in builders:
        return NOT_ALLOWED
    if repository is None:
        return NOT_RECOGNISED
    if repository not in approved:
        return NOT_APPROVED

    return ""


def record_builds(
    folder: Path, builders: Collection[str], approved: Collection[str]
) -> list[Build]:
    """Add a build for each story that has none, and return them all."""
    builds = read_builds(folder)
    recorded = {build.story for build in builds}

    for story in read_stories(folder):
        number = int(story["number"])
        if number in recorded:
            continue

        started_by, repository = story["started_by"], story.get("repository")
        reason = why_refused(started_by, repository, builders, approved)
        state: BuildState = "refused" if reason else "accepted"
        builds.append(Build(number, story["at"], started_by, repository, state, reason))

    builds.sort(key=lambda build: build.story)
    write_builds(folder, builds)

    return builds


def read_record(id: str, root: Path) -> BuildRecord:
    """The record handed over with a build."""
    if not BUILD_ID.fullmatch(id):
        raise BuildError("That is not a build id.")

    try:
        found = json.loads((root / id / RECORD_FILE).read_text(encoding="utf-8"))
        record = BuildRecord(**{field.name: found[field.name] for field in fields(BuildRecord)})
    except (OSError, ValueError, KeyError, TypeError):
        raise BuildError(f"The record of build {id} could not be read.") from None

    if record.id != id or not all(isinstance(value, str) for value in asdict(record).values()):
        raise BuildError(f"The record of build {id} is not a good one.")

    return record
