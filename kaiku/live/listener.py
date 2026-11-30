"""The live listener: transcribe the call as it is recorded, and find each request.

It runs on its own thread beside the recorder, because Whisper keeps the
processor busy for seconds at a time. Each pass transcribes the next chunk
of every stream that has one, rebuilds the timeline, and looks for "Kaiku
issue". A request is ready once its speaker has been quiet for a while, or
a set time after the trigger, and is then written to live/triggers.json and
handed on.

A user story is handed on apart from the requests, once its stop has been
heard and everybody has been transcribed as far as the stop. One still open
when the call ends is left to the final pass.
"""

import json
import math
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kaiku.detect.requests import as_lines, window
from kaiku.detect.trigger import (
    DEFAULT_SPOKEN,
    STORY_KINDS,
    Kind,
    SpokenNames,
    Trigger,
    find_triggers,
    story_spans,
)
from kaiku.frames import FramesError, extract_frame, frame_path, frame_size
from kaiku.live.chunks import ChunkError, LiveStream, live_model
from kaiku.meeting import Meeting, MeetingError, load_meeting
from kaiku.settings import Settings
from kaiku.stories import number_stories, remember_marks, tell_stories, write_live_story
from kaiku.transcribe.timeline import TimedWord, build_timeline, offset_seconds
from kaiku.transcribe.whisper import WhisperModel

LIVE_TRIGGERS = "triggers.json"

# The same trigger heard again, by the same speaker within this, is the same request.
SAME_TRIGGER_SECONDS = 2.0

POLL = 2.0


@dataclass
class LiveTrigger:
    number: int
    speaker: str
    at: float
    heard: str
    kind: Kind = "issue"
    ready: bool = False
    entry: dict[str, Any] | None = None


@dataclass
class TriggerBook:
    """Every trigger found so far, numbered in the order found, for good."""

    triggers: list[LiveTrigger] = field(default_factory=list)

    def find(self, trigger: Trigger) -> LiveTrigger | None:
        for known in self.triggers:
            close = abs(known.at - trigger.at) <= SAME_TRIGGER_SECONDS
            if known.speaker == trigger.speaker and close:
                return known

        return None

    def update(self, found: Sequence[Trigger]) -> list[LiveTrigger]:
        """Add the triggers not seen before, and return them."""
        added: list[LiveTrigger] = []

        for trigger in found:
            if self.find(trigger) is not None:
                continue

            number = len(self.triggers) + 1
            known = LiveTrigger(number, trigger.speaker, trigger.at, trigger.heard, trigger.kind)
            self.triggers.append(known)
            added.append(known)

        return added


def is_ready(
    trigger: LiveTrigger,
    timeline: Sequence[TimedWord],
    heard_until: float,
    settings: Settings,
) -> bool:
    """Ready once the speaker has been quiet long enough, or long enough has passed.

    heard_until is how far into the meeting the speaker's audio has been
    transcribed. Other people speaking does not end the request, because a
    reply often adds to it.
    """
    if heard_until - trigger.at >= settings.live_wait_seconds:
        return True

    spoken = [w.end for w in timeline if w.speaker == trigger.speaker and w.at >= trigger.at]
    last = max(spoken, default=trigger.at)

    return heard_until - last >= settings.live_quiet_seconds


def needed_until(trigger: LiveTrigger, timeline: Sequence[TimedWord], settings: Settings) -> float:
    """How far the builders must be transcribed before the request is ready.

    That is as far as its speaker has talked, but never past the longest
    wait, so somebody who keeps talking does not hold it up for good.
    """
    spoken = [w.end for w in timeline if w.speaker == trigger.speaker and w.at >= trigger.at]

    return min(max(spoken, default=trigger.at), trigger.at + settings.live_wait_seconds)


def entry_for(
    meeting: Meeting, trigger: LiveTrigger, timeline: Sequence[TimedWord], stop: float | None
) -> dict[str, Any]:
    """The trigger's entry, in the shape write_triggers writes, with its frame if shared."""
    frame = extract_frame(meeting, trigger.at, frame_path(meeting, trigger.number))
    lines = as_lines(window(list(timeline), trigger.at, stop))

    return {
        "number": trigger.number,
        "at": round(trigger.at, 2),
        "speaker": trigger.speaker,
        "heard": trigger.heard,
        "kind": trigger.kind,
        "frame": str(frame.relative_to(meeting.folder)) if frame is not None else None,
        "frame_size": list(frame_size(frame)) if frame is not None else None,
        "lines": [
            {"speaker": line.speaker, "at": round(line.at, 2), "text": line.text} for line in lines
        ],
    }


@dataclass
class Listener:
    folder: Path
    settings: Settings
    on_ready: Callable[[dict[str, Any]], None] = lambda entry: None
    kinds: tuple[Kind, ...] = ("issue",)
    on_story: Callable[[dict[str, Any]], None] = lambda entry: None
    spoken: SpokenNames = field(default_factory=lambda: DEFAULT_SPOKEN)
    make_model: Callable[[Settings], WhisperModel] = live_model
    say: Callable[[str], None] = print
    streams: dict[str, LiveStream] = field(default_factory=dict)
    book: TriggerBook = field(default_factory=TriggerBook)
    told: set[int] = field(default_factory=set)
    _model: WhisperModel | None = None

    @property
    def triggers_path(self) -> Path:
        return self.folder / "live" / LIVE_TRIGGERS

    def _stream(self, name: str, audio: Path) -> LiveStream:
        if name not in self.streams:
            self.streams[name] = LiveStream(
                name, audio, self.folder, self.settings.live_whisper_model
            )

        return self.streams[name]

    def _write(self) -> None:
        entries = [t.entry for t in self.book.triggers if t.entry is not None]
        self.triggers_path.parent.mkdir(parents=True, exist_ok=True)
        self.triggers_path.write_text(json.dumps(entries, indent=1), encoding="utf-8")

    def _hand_on_stories(
        self,
        marks: Sequence[Trigger],
        timeline: list[TimedWord],
        heard: dict[str, float],
        *,
        drained: bool,
    ) -> None:
        """Hand on each story that has stopped, once, when all of it has been transcribed."""
        spans, _ = story_spans(marks, timeline, self.settings.builders)

        # Somebody who has left the call is never transcribed as far as the
        # stop, so the others being well past it is enough.
        least, most = min(heard.values()), max(heard.values())
        ready = [
            span
            for span in spans
            if span.ended == "stopped"
            and (
                drained
                or least >= span.ends_at
                or most >= span.ends_at + self.settings.live_wait_seconds
            )
        ]

        stories, _ = tell_stories(ready, timeline)
        for story in number_stories(self.folder, stories):
            number = story.span.number
            if number in self.told:
                continue

            self.told.add(number)
            entry = write_live_story(self.folder, story)
            self.say(f"Live: user story {number} from {story.span.started_by} is ready.")
            self.on_story({**entry, "kind": "story"})

    def listen_once(self, *, final: bool = False) -> int:
        """One pass. Returns how many chunks were transcribed.

        With final set the recording has stopped: what is left is transcribed,
        and once nothing is left, every trigger still waiting is made ready.
        """
        try:
            meeting = load_meeting(self.folder)
        except MeetingError:
            return 0  # nobody has joined yet, or a file is not written yet

        if self._model is None:
            self._model = self.make_model(self.settings)

        done = 0
        for person in meeting.participants:
            stream = self._stream(person.name, person.audio)
            if stream.step(self._model, self.settings, final=final):
                done += 1
                behind = stream.available - stream.next_start
                if behind > self.settings.live_chunk_seconds + self.settings.live_overlap_seconds:
                    self.say(f"Live: {person.name} is {behind:.0f} seconds behind the call.")

        transcripts = [self.streams[p.name].transcript() for p in meeting.participants]
        timeline = build_timeline(meeting, transcripts)
        self.book.update(find_triggers(timeline, self.kinds))
        marks = find_triggers(timeline, STORY_KINDS, self.spoken)

        heard = {
            p.name: self.streams[p.name].next_start + offset_seconds(meeting, p.started_at)
            for p in meeting.participants
        }

        drained = final and done == 0
        if heard:
            self._hand_on_stories(marks, timeline, heard, drained=drained)

        remember_marks(self.folder, [mark.at for mark in marks])

        # Only a builder can start a story. Past where one is transcribed to,
        # a private story may have begun, so no request uses those words. If
        # a builder has left, a later request is ready when the call ends.
        builders = [at for name, at in heard.items() if name in self.settings.builders]
        known = math.inf if drained else min(builders, default=math.inf)

        waiting = [t for t in self.book.triggers if not t.ready]
        for trigger in waiting:
            ready = is_ready(trigger, timeline, heard[trigger.speaker], self.settings)
            covered = needed_until(trigger, timeline, self.settings) <= known
            if not ((ready and covered) or drained):
                continue

            # A request also ends where a story starts or stops, so the words
            # of a private story never go into one raised before it.
            times = [t.at for t in self.book.triggers] + [mark.at for mark in marks]
            stop = min([known, *(at for at in times if at > trigger.at)])
            trigger.entry = entry_for(meeting, trigger, timeline, stop)
            trigger.ready = True
            self._write()
            self.say(f"Live: request {trigger.number} from {trigger.speaker} is ready.")
            self.on_ready(trigger.entry)

        return done

    def run(self, stop: threading.Event) -> None:
        """Listen until stop is set, then finish what is left of the recording."""
        while not stop.is_set():
            try:
                self.listen_once()
            except (ChunkError, FramesError) as error:
                self.say(f"Live: {error}")
            stop.wait(POLL)

        try:
            while self.listen_once(final=True):
                pass
        except (ChunkError, FramesError) as error:
            self.say(f"Live: {error}")


def start_listener(listener: Listener) -> tuple[threading.Thread, threading.Event]:
    """Run the listener on its own thread. Set the event to make it finish."""
    stop = threading.Event()
    thread = threading.Thread(target=listener.run, args=(stop,), name="kaiku-listener")
    thread.start()

    return thread, stop
