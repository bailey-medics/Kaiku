"""The repositories a story may be built in, and what each is called aloud.

KAIKU_BUILD_REPOS names a file kept out of git:

    [
      {"name": "turva", "checkout": "~/github/turva", "heard": ["turver"]},
      {"name": "other-app", "checkout": "~/github/other-app"}
    ]

A name is lower-case words joined by hyphens, and is said as those words.
checkout is the repository's main checkout, never a worktree. "heard" lists
what Whisper writes for the name when it mishears it.

Turva is always approved. Its checkout is KAIKU_TURVA_PATH unless the file
gives another.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kaiku.detect.trigger import DEFAULT_REPOSITORY, normalise
from kaiku.settings import Settings, SettingsError

NAME = re.compile(r"[a-z]+(-[a-z]+)*")


@dataclass(frozen=True)
class Repositories:
    """Each approved name's main checkout, and the name each set of spoken words means."""

    checkouts: dict[str, Path]
    spoken: dict[tuple[str, ...], str]


def _spoken_words(text: str) -> tuple[str, ...]:
    words = (normalise(word) for word in text.replace("-", " ").split())

    return tuple(word for word in words if word)


def _read(path: Path) -> list[dict[str, Any]]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SettingsError(f"KAIKU_BUILD_REPOS: {path.name} could not be read: {error}") from None

    if not isinstance(found, list) or not all(isinstance(entry, dict) for entry in found):
        raise SettingsError(f"KAIKU_BUILD_REPOS: {path.name} must hold a list of repositories.")

    return found


def load_repositories(settings: Settings) -> Repositories:
    """The approved repositories. Anything wrong with the file is a SettingsError."""
    entries = _read(settings.build_repos) if settings.build_repos is not None else []
    if not any(entry.get("name") == DEFAULT_REPOSITORY for entry in entries):
        entries = [
            {"name": DEFAULT_REPOSITORY, "checkout": str(settings.turva_path)},
            *entries,
        ]

    checkouts: dict[str, Path] = {}
    spoken: dict[tuple[str, ...], str] = {}

    for entry in entries:
        name, checkout, heard = entry.get("name"), entry.get("checkout"), entry.get("heard", [])

        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise SettingsError(
                f"KAIKU_BUILD_REPOS: {name!r} must be lower-case words joined by hyphens."
            )
        if name in checkouts:
            raise SettingsError(f"KAIKU_BUILD_REPOS: {name} is listed twice.")
        if not isinstance(checkout, str) or not Path(checkout).expanduser().is_absolute():
            raise SettingsError(f"KAIKU_BUILD_REPOS: {name} needs its checkout's full path.")
        if not isinstance(heard, list) or not all(isinstance(text, str) for text in heard):
            raise SettingsError(f'KAIKU_BUILD_REPOS: "heard" for {name} must be a list of text.')

        checkouts[name] = Path(checkout).expanduser()

        for text in (name, *heard):
            words = _spoken_words(text)
            if not words:
                raise SettingsError(f'KAIKU_BUILD_REPOS: "heard" for {name} has one with no words.')
            if spoken.get(words, name) != name:
                raise SettingsError(
                    f"KAIKU_BUILD_REPOS: {text!r} is listed for both {spoken[words]} and {name}."
                )
            spoken[words] = name

    return Repositories(checkouts, spoken)
