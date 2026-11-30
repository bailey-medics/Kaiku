"""Read Turva's `main`, for Claude to find the file a request is about.

Claude reads what people said and showed in a call while nobody is at the
keyboard, so it may run only these commands on Turva without asking. Git's
own commands have options that run programs or write files. Here the
options are fixed, and text or a path is never taken as one.
"""

import subprocess
from pathlib import Path

MAIN = "origin/main"


class TurvaError(Exception):
    """Turva's code could not be read. The message says why."""


def _git(checkout: Path, *args: str, none_found: bool = False) -> str:
    """Run git in the checkout. With none_found, its exit code 1 is an empty answer."""
    result = subprocess.run(
        ["git", "--no-pager", "-C", str(checkout), *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode == 1 and none_found:
        return ""
    if result.returncode != 0:
        raise TurvaError(f"git could not {args[0]} in {checkout}: {result.stderr.strip()}")

    return result.stdout


def fetch(checkout: Path) -> None:
    _git(checkout, "fetch", "--quiet", "--no-recurse-submodules", "origin")


def list_files(checkout: Path) -> str:
    """Every file on main, one to a line."""
    return _git(checkout, "ls-tree", "-r", "--name-only", "--full-tree", MAIN)


def search(checkout: Path, text: str) -> str:
    """Each line on main holding exactly this text, with its file and number."""
    if not text:
        raise TurvaError("there is no text to search for.")

    return _git(
        checkout, "grep", "-n", "-I", "--fixed-strings", "-e", text, MAIN, "--", none_found=True
    )


def show(checkout: Path, path: str) -> str:
    """One file on main. cat-file, unlike show, never runs a conversion program."""
    if not path:
        raise TurvaError("there is no path to show.")

    return _git(checkout, "cat-file", "blob", f"{MAIN}:{path}")
