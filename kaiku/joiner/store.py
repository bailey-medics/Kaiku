"""Where the bot's recordings go: one file per stream, and meeting.json.

Each chunk is appended to its file as soon as it arrives, so a crashed
browser loses seconds rather than the meeting. meeting.json is written
again whenever a stream starts, in the shape kaiku.meeting reads. A
stream whose id ends in ":s" is a screen share; the first becomes the
meeting's screen.
"""

import base64
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from kaiku.meeting import MANIFEST
from kaiku.settings import Purpose

SCREEN_SUFFIX = ":s"


def file_name(stream: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", stream) + ".webm"


@dataclass
class Stream:
    id: str
    name: str
    file: str
    started_at: str


@dataclass
class MeetingStore:
    folder: Path
    day: date
    purpose: Purpose = "dev"
    streams: dict[str, Stream] = field(default_factory=dict)

    def start(self, stream: str, name: str, started_at: str) -> None:
        """A stream's recorder began: note it and rewrite meeting.json."""
        self.folder.mkdir(parents=True, exist_ok=True)
        label = name.strip() or stream
        self.streams[stream] = Stream(stream, label, file_name(stream), started_at)
        self.write_manifest()

    def chunk(self, stream: str, data: str) -> None:
        """Append a base64 chunk of a stream's recording to its file."""
        with open(self.folder / file_name(stream), "ab") as out:
            out.write(base64.b64decode(data))

    def manifest(self) -> dict[str, Any]:
        people = [s for s in self.streams.values() if not s.id.endswith(SCREEN_SUFFIX)]
        screens = [s for s in self.streams.values() if s.id.endswith(SCREEN_SUFFIX)]
        data: dict[str, Any] = {
            "date": self.day.isoformat(),
            "purpose": self.purpose,
            "participants": [
                {"name": s.name, "audio": s.file, "started_at": s.started_at} for s in people
            ],
        }
        if screens:
            data["screen"] = {"video": screens[0].file, "started_at": screens[0].started_at}

        return data

    def write_manifest(self) -> None:
        path = self.folder / MANIFEST
        path.write_text(json.dumps(self.manifest(), indent=1), encoding="utf-8")
