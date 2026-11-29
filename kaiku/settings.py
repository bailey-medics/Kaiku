"""Kaiku's settings, read from the environment and a git-ignored .env file.

A variable already set in the environment wins over the file. Every setting
has a default except the room link, which only `kaiku join` needs.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, get_args

from dotenv import dotenv_values


class SettingsError(Exception):
    """A setting is missing or malformed. The message names it."""


# after: record the meeting, then process it once everyone has left.
# live: open issues during the call too, then process it as a final pass.
Mode = Literal["after", "live"]
MODES: tuple[Mode, ...] = get_args(Mode)

# dev: a paired programming session, whose requests become Turva issues.
# business: a business meeting, whose actions go to the Google Sheet too.
Purpose = Literal["dev", "business"]
PURPOSES: tuple[Purpose, ...] = get_args(Purpose)


@dataclass(frozen=True)
class Settings:
    room_link: str
    issue_repo: str
    turva_path: Path
    whisper_model: str
    whisper_compute_type: str
    whisper_beam_size: int
    keep_days: int
    mode: Mode
    live_whisper_model: str
    live_chunk_seconds: int
    live_overlap_seconds: int
    live_quiet_seconds: int
    live_wait_seconds: int
    sheet_id: str
    drive_folder_id: str
    google_key: Path
    people: Path
    # The speakers who may start a user story. Nobody may until it is set.
    builders: tuple[str, ...] = ()
    # The file listing where a story may be built. Without one, only Turva.
    build_repos: Path | None = None
    # The gh Kaiku runs: a name on PATH, or the real gh's path when the one
    # on PATH is a wrapper that swaps the token.
    gh: str = "gh"
    # Kept out of the repr, so printing the settings never shows it.
    github_token: str = field(default="", repr=False)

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
    "KAIKU_MODE": "after",
    "KAIKU_LIVE_WHISPER_MODEL": "base.en",
    "KAIKU_LIVE_CHUNK_SECONDS": "30",
    "KAIKU_LIVE_OVERLAP_SECONDS": "10",
    "KAIKU_LIVE_QUIET_SECONDS": "15",
    "KAIKU_LIVE_WAIT_SECONDS": "90",
    "KAIKU_SHEET_ID": "",
    "KAIKU_DRIVE_FOLDER_ID": "",
    "KAIKU_GOOGLE_KEY": "~/.config/kaiku/google-key.json",
    "KAIKU_PEOPLE": "~/.config/kaiku/people.json",
    "KAIKU_BUILDERS": "",
    "KAIKU_BUILD_REPOS": "",
    "KAIKU_GITHUB_TOKEN": "",
    "KAIKU_GH": "gh",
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


def _optional_path(values: dict[str, str], name: str) -> Path | None:
    text = values[name].strip()

    return Path(text).expanduser() if text else None


def _names(values: dict[str, str], name: str) -> tuple[str, ...]:
    """The names between the commas, each kept whole."""
    return tuple(part.strip() for part in values[name].split(",") if part.strip())


def _mode(values: dict[str, str]) -> Mode:
    raw = values["KAIKU_MODE"].strip()
    for mode in MODES:
        if raw == mode:
            return mode

    allowed = " or ".join(MODES)
    raise SettingsError(f"KAIKU_MODE must be {allowed}, not {raw!r}.")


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
        mode=_mode(values),
        live_whisper_model=_text(values, "KAIKU_LIVE_WHISPER_MODEL"),
        live_chunk_seconds=_positive_int(values, "KAIKU_LIVE_CHUNK_SECONDS"),
        live_overlap_seconds=_positive_int(values, "KAIKU_LIVE_OVERLAP_SECONDS"),
        live_quiet_seconds=_positive_int(values, "KAIKU_LIVE_QUIET_SECONDS"),
        live_wait_seconds=_positive_int(values, "KAIKU_LIVE_WAIT_SECONDS"),
        sheet_id=values["KAIKU_SHEET_ID"].strip(),
        drive_folder_id=values["KAIKU_DRIVE_FOLDER_ID"].strip(),
        google_key=Path(_text(values, "KAIKU_GOOGLE_KEY")).expanduser(),
        people=Path(_text(values, "KAIKU_PEOPLE")).expanduser(),
        builders=_names(values, "KAIKU_BUILDERS"),
        build_repos=_optional_path(values, "KAIKU_BUILD_REPOS"),
        gh=os.path.expanduser(_text(values, "KAIKU_GH")),
        github_token=values["KAIKU_GITHUB_TOKEN"].strip(),
    )
