"""Live issues: hand each ready request to Claude, then open its issue, one at a time.

This runs on its own thread, fed by the listener, so the listener carries
on transcribing while Claude works. The handover waits for the kaiku
session to be idle, so a person using it delays the live issues and never
loses them. A request that fails here is left for the final pass.
"""

import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from kaiku.detect.check import CheckError, check_live_request
from kaiku.frames import Box, FramesError, crop_path, cut_crop
from kaiku.handover import Handover, HandoverError, prompt_for_request
from kaiku.meeting import MeetingError, load_meeting
from kaiku.publish import PublishError, publish_one
from kaiku.settings import Settings


class HandsOver(Protocol):
    def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None: ...


Publisher = Callable[..., str | None]


@dataclass
class LiveIssues:
    folder: Path
    settings: Settings
    dry_run: bool
    handover: HandsOver = field(default_factory=Handover)
    publish: Publisher = publish_one
    say: Callable[[str], None] = print
    waiting: "queue.Queue[dict[str, Any] | None]" = field(default_factory=queue.Queue)

    def submit(self, entry: dict[str, Any]) -> None:
        """Queue a ready request from the listener."""
        self.waiting.put(entry)

    def handle(self, entry: dict[str, Any]) -> str | None:
        """Have Claude write the request, check it, and open its issue."""
        number = int(entry["number"])
        prompt = prompt_for_request(self.folder, self.settings.turva_path, number)
        self.handover.hand_over(self.folder, self.settings.turva_path, prompt)

        request = check_live_request(self.folder, number)
        meeting = load_meeting(self.folder)

        crop = request.get("crop")
        if crop and entry.get("frame"):
            box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
            cut_crop(self.folder / str(entry["frame"]), box, crop_path(meeting, number))

        return self.publish(meeting, entry, self.settings.issue_repo, dry_run=self.dry_run)

    def run(self) -> None:
        """Handle requests in the order they are queued, until finish() is called."""
        while True:
            entry = self.waiting.get()
            if entry is None:
                return

            number = entry["number"]
            try:
                done = self.handle(entry)
            except (CheckError, FramesError, HandoverError, MeetingError, PublishError) as error:
                self.say(f"Live: request {number} was not opened, so the final pass will: {error}")
                continue

            if done is not None:
                action = "Drafted" if self.dry_run else "Opened"
                self.say(f"Live: {action} request {number}: {done}")

    def start(self) -> threading.Thread:
        thread = threading.Thread(target=self.run, name="kaiku-live-issues")
        thread.start()

        return thread

    def finish(self, thread: threading.Thread) -> None:
        """Let every queued request be handled, then stop."""
        self.waiting.put(None)
        thread.join()
