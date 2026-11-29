"""Look for private details in what a build has changed in its worktree.

It finds only what Kaiku knows: each speaker's name, every name in the
people map, and any path to a recording. It cannot find a name, an
organisation or a detail it does not know, so finding nothing never
replaces a person's review.

Everything changed since the worktree left origin/main is searched,
committed or not, with every untracked file. A whole file is searched, not
only its changed lines. What it finds is given as a file and a line, and
never as the name: a file or folder with a name in it is shown as [hidden].
"""

import json
import os
import re
import subprocess
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from kaiku.builds import BuildError, BuildRecord
from kaiku.meeting import MANIFEST

HIDDEN = "[hidden]"

# A word's edge. An underscore counts as one, as in a file's name.
EDGE_BEFORE = r"(?<![^\W_])"
EDGE_AFTER = r"(?![^\W_])"


@dataclass(frozen=True)
class Finding:
    """Where a private detail is. With no line, it is in the file's own name."""

    path: str
    line: int | None = None

    def __str__(self) -> str:
        return f"{self.path}: its name" if self.line is None else f"{self.path}:{self.line}"


def fold(text: str) -> str:
    """The text with no capitals or accents, so each way of writing a name matches."""
    apart = unicodedata.normalize("NFKD", text.replace("’", "'"))

    return "".join(letter for letter in apart if not unicodedata.combining(letter)).casefold()


def speaker_names(meeting: Path) -> list[str]:
    """Each speaker in meeting.json. The recordings it names may have been deleted."""
    try:
        data = json.loads((meeting / MANIFEST).read_text(encoding="utf-8"))
        names = [person["name"] for person in data["participants"]]
    except (OSError, ValueError, KeyError, TypeError):
        raise BuildError(f"The meeting's {MANIFEST} could not be read.") from None

    if not names or not all(isinstance(name, str) and name.strip() for name in names):
        raise BuildError(f"The meeting's {MANIFEST} does not name every speaker.")

    return names


def private_pattern(names: Collection[str], meeting: Path) -> re.Pattern[str]:
    """Matches a name, any part of one but an initial, or a path to a recording."""
    wanted: set[str] = set()

    for name in names:
        whole = " ".join(fold(name).split())
        parts = [part.strip(".,()[]\"'") for part in re.split(r"[\s-]+", whole)]
        wanted.update([whole, *(part for part in parts if len(part) > 1)])

    said = [re.escape(text).replace(r"\ ", r"\s+") for text in sorted(wanted) if text]
    paths = [r"recordings[/\\]", re.escape(fold(meeting.name)) + EDGE_AFTER]

    return re.compile(f"{EDGE_BEFORE}(?:(?:{'|'.join(said)}){EDGE_AFTER}|{'|'.join(paths)})")


def _git(worktree: Path, *args: str) -> str:
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}

    try:
        done = subprocess.run(
            ["git", "-C", str(worktree), *args], capture_output=True, check=True, env=env
        )
    except (OSError, subprocess.CalledProcessError):
        raise BuildError(f"git {args[0]} failed in the build's worktree.") from None

    return os.fsdecode(done.stdout)


def changed_files(worktree: Path) -> list[str]:
    """Every file changed since the worktree left origin/main, and every untracked one."""
    top = _git(worktree, "rev-parse", "--show-toplevel").rstrip("\n")
    if Path(top) != worktree:
        raise BuildError("The build's worktree is not a worktree of its own.")

    base = _git(worktree, "merge-base", "HEAD", "refs/remotes/origin/main").strip()
    changed = _git(worktree, "diff", "--name-only", "--no-renames", "-z", base)
    untracked = _git(worktree, "ls-files", "--others", "--exclude-standard", "-z")

    return sorted({path for path in (changed + untracked).split("\0") if path})


def _content(path: Path) -> str:
    """What a file holds, or where a link points, or nothing when it was deleted."""
    try:
        if path.is_symlink():
            return os.readlink(path)
        if not os.path.lexists(path):
            return ""

        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        raise BuildError("A changed file in the build's worktree could not be read.") from None


def find_private(record: BuildRecord, people: dict[str, str]) -> tuple[list[Finding], int]:
    """Each private detail in what the build changed, and how many files were searched."""
    worktree, meeting = Path(record.worktree), Path(record.meeting)
    names = [*speaker_names(meeting), *people.keys(), *people.values()]
    pattern = private_pattern(names, meeting)
    files = changed_files(worktree)
    findings: list[Finding] = []

    for name in files:
        parts = name.split("/")
        shown = "/".join(HIDDEN if pattern.search(fold(part)) else part for part in parts)
        # A path such as recordings/ spans two parts, so the whole is searched too.
        if shown != name or pattern.search(fold(name)):
            findings.append(Finding(shown))

        for number, line in enumerate(_content(worktree / name).splitlines(), start=1):
            if pattern.search(fold(line)):
                findings.append(Finding(shown, number))

    return findings, len(files)
