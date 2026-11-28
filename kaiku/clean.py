"""Delete meeting folders older than the number of days set in KAIKU_KEEP_DAYS.

Only folders directly inside recordings/ that hold a meeting.json are
considered, and a folder's age is the date in its meeting.json. Anything
else is left alone, so a mistake cannot reach outside the recordings.
"""

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

from kaiku.meeting import MANIFEST

RECORDINGS = Path(__file__).resolve().parent.parent / "recordings"


def meeting_date(folder: Path) -> date | None:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        return date.fromisoformat(data["date"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clean(recordings: Path, keep_days: int, today: date) -> list[Path]:
    """Delete meeting folders older than keep_days, and return them."""
    if not recordings.is_dir():
        return []

    cutoff = today - timedelta(days=keep_days)
    deleted: list[Path] = []

    for folder in sorted(recordings.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            continue

        held = meeting_date(folder)
        if held is not None and held < cutoff:
            shutil.rmtree(folder)
            deleted.append(folder)

    return deleted
