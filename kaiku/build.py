"""Hand each user story's build to Claude in a worktree, and carry on.

The worktree scripts in mark-house-style do the work: they find a free
worktree, or make one, and start the build in it. Kaiku waits for them, and
never for the build. Its own Claude session takes no part, so it still
cannot change the repository.

Each build is saved in builds.json before each step. It is saved as started
before anything is sent, and changed only once the script says that nothing
was. So a crash at the wrong moment can leave a build marked as started when
it was not, and can never send one twice. Only one Kaiku at a time works on
a meeting's builds.

No reason saved or printed here has anything from a story in it.
"""

import fcntl
import json
import os
import secrets
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from kaiku.builds import (
    RECORD_FILE,
    Build,
    BuildError,
    BuildRecord,
    builds_root,
    read_builds,
    read_record,
    record_builds,
    why_refused,
    write_builds,
)
from kaiku.detect.check import CheckError
from kaiku.frames import FramesError
from kaiku.settings import Settings
from kaiku.stories import check_story, read_stories, real_meeting_folder, story_path

HOUSE = Path.home() / "github" / "mark-house-style" / "scripts"
WORKTREES = HOUSE / "worktree" / "worktrees.py"
NEW_WORKTREE = HOUSE / "worktree" / "new_worktree.py"
START_BUILD = HOUSE / "worktree" / "start_build.py"
NOTIFICATION = HOUSE / "notification" / "notification.sh"

KAIKU = Path(__file__).resolve().parent.parent
LOCK_FILE = "builds.lock"

# What worktrees.py exits with when none is free, or the one checked is in use.
NONE_FREE = 3

# What start_build.py exits with for each state it prints. They must agree.
START_CODES = {"started": 0, "failed": 1, "in-use": 3, "waiting": 4, "unsure": 5}

# How long each script may take, in seconds. A new worktree installs packages.
LOOK_SECONDS = 120.0
MAKE_SECONDS = 1800.0
START_SECONDS = 300.0

SENDING = "it was being sent, so it may have started"
UNSURE = "it may have started, so look at its worktree"

Run = Callable[[Sequence[str], float], "subprocess.CompletedProcess[str]"]


def script_environment() -> dict[str, str]:
    """This environment without Kaiku's settings, tokens or anything that misleads git."""
    left_out = ("GH_TOKEN", "GITHUB_TOKEN", "VIRTUAL_ENV", "CLAUDE_PROJECT_DIR")

    return {
        name: value
        for name, value in os.environ.items()
        if name not in left_out and not name.startswith(("KAIKU_", "GIT_"))
    }


def run_script(command: Sequence[str], seconds: float) -> "subprocess.CompletedProcess[str]":
    """Run a script and keep what it prints. Its errors go to this run's own."""
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
        timeout=seconds,
        env=script_environment(),
    )


def send_banner(message: str) -> None:
    """Show a banner for Kaiku. One that fails never stops a build."""
    payload = json.dumps({"cwd": str(KAIKU), "message": message})

    try:
        subprocess.run(
            [str(NOTIFICATION), "needs-input"],
            input=payload,
            text=True,
            capture_output=True,
            check=False,
            timeout=LOOK_SECONDS,
            env=script_environment(),
        )
    except (OSError, subprocess.SubprocessError) as error:
        print(f"The banner was not sent: {type(error).__name__}.", file=sys.stderr)


@dataclass(frozen=True)
class Tools:
    """What reaches outside the meeting folder: the real ones, or the tests' stand-ins."""

    run: Run = run_script
    banner: Callable[[str], None] = send_banner


@contextmanager
def builds_lock(folder: Path) -> Iterator[None]:
    """Hold a meeting's builds, waiting for any other Kaiku to finish with them."""
    with open(folder / LOCK_FILE, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _run(tools: Tools, seconds: float, *command: str | Path) -> "subprocess.CompletedProcess[str]":
    name = Path(command[0]).name

    try:
        return tools.run([str(part) for part in command], seconds)
    except subprocess.TimeoutExpired:
        raise BuildError(f"{name} took too long") from None
    except (OSError, ValueError) as error:
        raise BuildError(f"{name} could not be run ({type(error).__name__})") from None


def _held(tools: Tools) -> set[str]:
    """The id of every reservation. Each line of the list is a worktree, its id and when."""
    done = _run(tools, LOOK_SECONDS, WORKTREES, "list")
    if done.returncode != 0:
        raise BuildError("the reservations could not be read")

    return {word for line in done.stdout.splitlines() for word in line.split()}


def _worktree_from(text: str) -> tuple[str, str]:
    """The worktree and the reservation that a script printed."""
    try:
        found: Any = json.loads(text)
        worktree, reservation = found["worktree"], found["reservation"]
    except (ValueError, KeyError, TypeError):
        worktree, reservation = None, None

    if not (isinstance(worktree, str) and isinstance(reservation, str) and reservation):
        raise BuildError("what the worktree script printed could not be read")
    if not Path(worktree).is_absolute():
        raise BuildError("the worktree script gave no full path")

    return worktree, reservation


def _find_worktree(tools: Tools, checkout: Path) -> tuple[str, str]:
    """Reserve a free worktree, or make one when none is free."""
    done = _run(tools, LOOK_SECONDS, WORKTREES, "free", checkout)
    if done.returncode == 0:
        return _worktree_from(done.stdout)
    if done.returncode != NONE_FREE:
        raise BuildError("a free worktree could not be looked for")

    done = _run(tools, MAKE_SECONDS, NEW_WORKTREE, checkout)
    if done.returncode != 0:
        raise BuildError("no worktree was free, and a new one could not be made")

    return _worktree_from(done.stdout)


def write_record(record: BuildRecord, root: Path) -> None:
    """Write a build's record, for this user alone to read."""
    folder = root / record.id
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder.mkdir(exist_ok=True, mode=0o700)
    if folder.is_symlink():
        raise BuildError("the folder for its record is a link")
    folder.chmod(0o700)

    new = folder / "build.new"
    new.unlink(missing_ok=True)
    handle = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(handle, "w", encoding="utf-8") as file:
        json.dump(asdict(record), file, indent=1)
    new.replace(folder / RECORD_FILE)


class Starter:
    """Starts a meeting's builds. Use it only while holding the meeting's lock."""

    def __init__(
        self,
        folder: Path,
        recordings: Path,
        settings: Settings,
        checkouts: dict[str, Path],
        tools: Tools,
    ) -> None:
        self.folder = folder
        self.recordings = recordings
        self.settings = settings
        self.checkouts = checkouts
        self.tools = tools

    def save(self, build: Build) -> Build:
        """Save one build, and leave the others as they are."""
        others = [other for other in read_builds(self.folder) if other.story != build.story]
        write_builds(self.folder, sorted([*others, build], key=lambda each: each.story))

        return build

    def check(self, build: Build) -> tuple[Path, Path]:
        """The story's own file and the main checkout, once all is checked again."""
        if not all(script.is_file() for script in (WORKTREES, NEW_WORKTREE, START_BUILD)):
            raise BuildError("the worktree scripts in mark-house-style are missing")

        try:
            meeting = real_meeting_folder(self.folder, self.recordings).resolve()
        except FramesError:
            raise BuildError("its meeting folder is not directly inside recordings/") from None

        try:
            stories = read_stories(meeting)
            story = next((each for each in stories if each["number"] == build.story), None)
            if story is None or story["started_by"] != build.started_by:
                raise BuildError("its meeting no longer has this story")

            path = story_path(meeting, build.story)
            check_story(path)
        except (CheckError, OSError, ValueError, KeyError, TypeError):
            raise BuildError("its written story is missing or is not a good one") from None

        if path.resolve() != path:
            raise BuildError("its written story is a link")

        reason = why_refused(
            build.started_by, build.repository, self.settings.builders, self.checkouts
        )
        if reason or build.repository is None:
            raise BuildError(reason)

        checkout = self.checkouts[build.repository].resolve()
        if not checkout.is_dir():
            raise BuildError("its repository's main checkout is missing")

        return path, checkout

    def reserve(self, build: Build, checkout: Path) -> Build:
        """Give the build a worktree: the one it still holds, or another."""
        if build.reservation and build.reservation in _held(self.tools):
            check = ("check", build.worktree, "--own", build.reservation)
            done = _run(self.tools, LOOK_SECONDS, WORKTREES, *check)
            if done.returncode != 0:
                raise BuildError(
                    f"{Path(build.worktree).name}, which is reserved for it, is in use. Make it "
                    f"free, or run worktrees.py release {build.reservation} to use another"
                )

            return build

        worktree, reservation = _find_worktree(self.tools, checkout)

        return self.save(replace(build, worktree=worktree, reservation=reservation))

    def send(self, build: Build, checkout: Path) -> Build:
        """Start the build in its worktree. It is already saved as started."""
        command = (START_BUILD, checkout, build.worktree, build.reservation, build.id)

        try:
            done = _run(self.tools, START_SECONDS, *command)
            found: Any = json.loads(done.stdout)
            state, reason = found["state"], str(found["reason"])
            agrees = START_CODES[state] == done.returncode
        except (BuildError, ValueError, KeyError, TypeError):
            agrees, state, reason = False, "", ""

        if not agrees:
            # It sends a banner itself when it is unsure, but here it may not have.
            self.tools.banner("A user story's build may have started. Look at its worktree.")
            return self.save(replace(build, reason=UNSURE))
        if state == "started":
            return self.save(replace(build, reason=""))
        if state == "unsure":
            return self.save(replace(build, reason=UNSURE))
        if state == "waiting":
            return self.save(replace(build, state="waiting", reason=reason))

        return self.fail(build, reason)

    def fail(self, build: Build, reason: str) -> Build:
        """Save why a build did not start, and say on a banner that it did not."""
        failed = self.save(replace(build, state="failed", reason=reason))
        self.tools.banner(f"User story {build.story} was not built. Kaiku's output says why.")

        return failed

    def start(self, build: Build) -> Build:
        """Take one build as far as it will go. A failure is saved, never raised."""
        try:
            path, checkout = self.check(build)

            id = build.id or secrets.token_hex(8)
            build = self.save(replace(build, state="reserved", id=id, reason=""))
            build = self.reserve(build, checkout)

            record = BuildRecord(
                id=build.id,
                date=datetime.now(UTC).isoformat(timespec="seconds"),
                repository=build.repository or "",
                checkout=str(checkout),
                worktree=build.worktree,
                reservation=build.reservation,
                meeting=str(path.parent.parent),
                story=str(path),
            )
            write_record(record, builds_root())
            build = self.save(replace(build, state="started", reason=SENDING))
        except (BuildError, OSError) as error:
            reason = str(error) if isinstance(error, BuildError) else type(error).__name__
            return self.fail(self._latest(build), reason)

        return self.send(build, checkout)

    def _latest(self, build: Build) -> Build:
        """The build as last saved, which may hold a worktree this run had just found."""
        return next(each for each in read_builds(self.folder) if each.story == build.story)


def start_builds(
    folder: Path,
    recordings: Path,
    settings: Settings,
    checkouts: dict[str, Path],
    *,
    dry_run: bool,
    tools: Tools | None = None,
) -> list[Build]:
    """Record each story's build and, except in a dry run, start each one not yet tried.

    One saved as reserved was never sent, so it is picked up again. One that
    failed or is waiting is left for `kaiku build`.
    """
    with builds_lock(folder):
        builds = record_builds(folder, settings.builders, checkouts)
        if dry_run:
            return builds

        starter = Starter(folder, recordings, settings, checkouts, tools or Tools())

        return [
            starter.start(build) if build.state in ("accepted", "reserved") else build
            for build in builds
        ]


def start_one(
    folder: Path,
    number: int,
    recordings: Path,
    settings: Settings,
    checkouts: dict[str, Path],
    tools: Tools | None = None,
) -> Build:
    """Start one build by hand, unless it was refused or may have started."""
    try:
        real = real_meeting_folder(folder, recordings)
    except FramesError as error:
        raise BuildError(str(error)) from None

    with builds_lock(real):
        build = next((each for each in read_builds(real) if each.story == number), None)
        if build is None:
            raise BuildError(f"The meeting has no build for user story {number}.")
        if build.state == "refused":
            raise BuildError(f"User story {number} may not be built: {build.reason}.")
        if build.state == "started":
            raise BuildError(
                f"User story {number} has already started, or may have, in {build.worktree}."
            )

        return Starter(real, recordings, settings, checkouts, tools or Tools()).start(build)


def clean_builds(root: Path, keep_days: int, today: date, tools: Tools | None = None) -> list[str]:
    """Delete each build's folder older than keep_days, and return their ids.

    A folder's age is the date in its record. A link, a folder whose record
    cannot be read, and a build whose reservation is still held are all left
    alone. So is everything when the reservations cannot be read.
    """
    if root.is_symlink() or not root.is_dir():
        return []

    cutoff = today - timedelta(days=keep_days)
    old: list[BuildRecord] = []

    for folder in sorted(root.iterdir()):
        if folder.is_symlink() or not folder.is_dir() or (folder / RECORD_FILE).is_symlink():
            continue

        try:
            record = read_record(folder.name, root)
            made = datetime.fromisoformat(record.date).date()
        except (BuildError, ValueError):
            continue

        if made < cutoff:
            old.append(record)

    if not old:
        return []

    try:
        held = _held(tools or Tools())
    except BuildError:
        print("Left the old build records, as the reservations could not be read.")
        return []

    deleted = [record.id for record in old if record.reservation not in held]
    for id in deleted:
        shutil.rmtree(root / id)

    return deleted
