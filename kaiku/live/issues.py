"""Live issues: hand each ready request to Claude, then open its issue, one at a time.

In a business meeting the same queue takes "Kaiku action" and "Kaiku done":
Claude writes the action or the tick, and the sheet is written at once. A
user story joins it too: Claude writes it up, and nothing is published.

This runs on its own thread, fed by the listener, so the listener carries
on transcribing while Claude works. The handover waits for the kaiku
session to be idle, so a person using it delays the live issues and never
loses them. A request that fails here is left for the final pass.
"""

import json
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from kaiku.business import BusinessError, check_live_business, publish_business
from kaiku.detect.check import CheckError, check_live_request
from kaiku.frames import Box, FramesError, crop_path, cut_crop
from kaiku.handover import (
    Handover,
    HandoverError,
    prompt_for_live_business,
    prompt_for_live_story,
    prompt_for_request,
)
from kaiku.meeting import MeetingError, load_meeting
from kaiku.publish import PublishError, checked_gh_runner, gh_runner, publish_one
from kaiku.settings import Settings
from kaiku.sheet import Sheet, SheetError, Uploader, load_people
from kaiku.stories import check_live_story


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
    sheet: Sheet | None = None
    uploader: Uploader | None = None
    waiting: "queue.Queue[dict[str, Any] | None]" = field(default_factory=queue.Queue)

    def submit(self, entry: dict[str, Any]) -> None:
        """Queue a ready request from the listener."""
        self.waiting.put(entry)

    def handle_business(self, entry: dict[str, Any]) -> str | None:
        """Have Claude write the action or tick, check it, and write it to the sheet."""
        number = int(entry["number"])
        prompt = prompt_for_live_business(self.folder, number)
        self.handover.hand_over(self.folder, self.settings.turva_path, prompt)

        people = load_people(self.settings.people)
        check_live_business(self.folder, number, people)
        meeting = load_meeting(self.folder)

        action = self.folder / "actions" / f"{number}.json"
        if entry["kind"] == "action" and entry.get("frame") and action.is_file():
            crop = json.loads(action.read_text(encoding="utf-8")).get("crop")
            if crop:
                box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
                cut_crop(self.folder / str(entry["frame"]), box, crop_path(meeting, number))

        changes = publish_business(
            meeting,
            self.sheet,
            people,
            uploader=self.uploader,
            dry_run=self.dry_run,
            triggers=[entry],
        )

        return " ".join(changes) if changes else None

    def handle_story(self, entry: dict[str, Any]) -> str:
        """Have Claude write the user story, and check it. It is never published."""
        number = int(entry["number"])
        prompt = prompt_for_live_story(self.folder, number)
        self.handover.hand_over(self.folder, self.settings.turva_path, prompt)
        path = check_live_story(self.folder, number)

        return str(path.relative_to(self.folder))

    def handle(self, entry: dict[str, Any]) -> str | None:
        """Have Claude write what the entry asks for, check it, and publish all but a story."""
        if entry.get("kind") == "story":
            return self.handle_story(entry)

        if entry.get("kind", "issue") != "issue":
            return self.handle_business(entry)

        number = int(entry["number"])
        prompt = prompt_for_request(self.folder, self.settings.turva_path, number)
        self.handover.hand_over(self.folder, self.settings.turva_path, prompt)

        request = check_live_request(self.folder, number)
        meeting = load_meeting(self.folder)

        crop = request.get("crop")
        if crop and entry.get("frame"):
            box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
            cut_crop(self.folder / str(entry["frame"]), box, crop_path(meeting, number))

        token, gh = self.settings.github_token, self.settings.gh
        run = gh_runner(token, gh) if self.dry_run else checked_gh_runner(token, gh)

        return self.publish(meeting, entry, self.settings.issue_repo, dry_run=self.dry_run, run=run)

    def run(self) -> None:
        """Handle requests in the order they are queued, until finish() is called."""
        while True:
            entry = self.waiting.get()
            if entry is None:
                return

            number = entry["number"]
            try:
                done = self.handle(entry)
            except (
                BusinessError,
                CheckError,
                FramesError,
                HandoverError,
                MeetingError,
                PublishError,
                SheetError,
            ) as error:
                what = (
                    f"user story {number} was not written"
                    if entry.get("kind") == "story"
                    else f"request {number} was not opened"
                )
                self.say(f"Live: {what}, so the final pass will: {error}")
                continue

            if done is None:
                continue

            if entry.get("kind") == "story":
                self.say(f"Live: Wrote user story {number}: {done}")
            elif entry.get("kind", "issue") != "issue":
                where = "Would write to the sheet" if self.dry_run else "Wrote to the sheet"
                self.say(f"Live: {where} for trigger {number}: {done}")
            else:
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
