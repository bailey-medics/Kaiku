"""Clean up meeting folders older than the number of days set in KAIKU_KEEP_DAYS.

A folder with written user stories is emptied of everything but the stories
and its meeting.json, which still says when the meeting was. Any other
folder is deleted whole.

Only folders directly inside recordings/ that hold a meeting.json are
considered, and a folder's age is the date in its meeting.json. Anything
else is left alone, so a mistake cannot reach outside the recordings.
"""

import json
import shutil
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from kaiku.meeting import MANIFEST
from kaiku.stories import STORIES_FOLDER

RECORDINGS = Path(__file__).resolve().parent.parent / "recordings"


# All that is left of a folder with stories.
KEPT = (MANIFEST, STORIES_FOLDER)


@dataclass(frozen=True)
class Cleaned:
    """A folder the clean-up changed: emptied down to its stories, or deleted whole."""

    folder: Path
    kept_stories: bool


def meeting_date(folder: Path) -> date | None:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        return date.fromisoformat(data["date"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def has_stories(folder: Path) -> bool:
    """Whether the folder holds a written story, in a real stories/ folder and not a link."""
    stories = folder / STORIES_FOLDER

    return not stories.is_symlink() and any(path.is_file() for path in stories.glob("*.md"))


def empty_to_stories(folder: Path) -> bool:
    """Delete all but the stories and meeting.json, and say whether there was anything to."""
    extra = [path for path in sorted(folder.iterdir()) if path.name not in KEPT]

    for path in extra:
        # A link is removed itself, and what it points to is left alone.
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()

    return bool(extra)


def clean(recordings: Path, keep_days: int, today: date) -> list[Cleaned]:
    """Clean up meeting folders older than keep_days, and return those that changed."""
    if not recordings.is_dir():
        return []

    cutoff = today - timedelta(days=keep_days)
    cleaned: list[Cleaned] = []

    for folder in sorted(recordings.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            continue

        held = meeting_date(folder)
        if held is None or held >= cutoff:
            continue

        if not has_stories(folder):
            shutil.rmtree(folder)
            cleaned.append(Cleaned(folder, kept_stories=False))
        elif empty_to_stories(folder):
            cleaned.append(Cleaned(folder, kept_stories=True))

    return cleaned
