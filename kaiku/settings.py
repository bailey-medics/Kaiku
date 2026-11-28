"""Kaiku's settings, read from the environment and a git-ignored .env file.

A variable already set in the environment wins over the file. Every setting
has a default except the room link, which only `kaiku join` needs.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


class SettingsError(Exception):
    """A setting is missing or malformed. The message names it."""


@dataclass(frozen=True)
class Settings:
    room_link: str
    issue_repo: str
    turva_path: Path
    whisper_model: str
    whisper_compute_type: str
    whisper_beam_size: int
    keep_days: int

    def require_room_link(self) -> str:
        """The room link, or a SettingsError when it is not set."""
        if not self.room_link:
            raise SettingsError("KAIKU_ROOM_LINK is not set. Add the room's link to .env.")

        return self.room_link


DEFAULTS: dict[str, str] = {
    "KAIKU_ROOM_LINK": "",
    "KAIKU_ISSUE_REPO": "turva-uk/turva",
    "KAIKU_TURVA_PATH": "~/github/turva",
    "KAIKU_WHISPER_MODEL": "small.en",
    "KAIKU_WHISPER_COMPUTE_TYPE": "int8",
    "KAIKU_WHISPER_BEAM_SIZE": "5",
    "KAIKU_KEEP_DAYS": "90",
}


def _positive_int(values: dict[str, str], name: str) -> int:
    raw = values[name].strip()

    try:
        number = int(raw)
    except ValueError:
        raise SettingsError(f"{name} must be a whole number, not {raw!r}.") from None

    if number < 1:
        raise SettingsError(f"{name} must be 1 or more, not {number}.")

    return number


def _text(values: dict[str, str], name: str) -> str:
    text = values[name].strip()
    if not text:
        raise SettingsError(f"{name} is empty.")

    return text


def load_settings(env_file: Path | None = None) -> Settings:
    """Read the settings: defaults, then the .env file, then the environment."""
    path = env_file if env_file is not None else Path(__file__).resolve().parent.parent / ".env"
    values = dict(DEFAULTS)

    if path.is_file():
        for name, value in dotenv_values(path).items():
            if name in DEFAULTS and value is not None:
                values[name] = value

    for name in DEFAULTS:
        if name in os.environ:
            values[name] = os.environ[name]

    repo = _text(values, "KAIKU_ISSUE_REPO")
    if repo.count("/") != 1:
        raise SettingsError(f"KAIKU_ISSUE_REPO must be owner/name, not {repo!r}.")

    return Settings(
        room_link=values["KAIKU_ROOM_LINK"].strip(),
        issue_repo=repo,
        turva_path=Path(_text(values, "KAIKU_TURVA_PATH")).expanduser(),
        whisper_model=_text(values, "KAIKU_WHISPER_MODEL"),
        whisper_compute_type=_text(values, "KAIKU_WHISPER_COMPUTE_TYPE"),
        whisper_beam_size=_positive_int(values, "KAIKU_WHISPER_BEAM_SIZE"),
        keep_days=_positive_int(values, "KAIKU_KEEP_DAYS"),
    )
