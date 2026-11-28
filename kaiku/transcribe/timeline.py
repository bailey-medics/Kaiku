"""Merge the per-person transcripts into one timeline in meeting time.

Meeting time is seconds from the earliest file's start, the screen share
included, so the same clock places a word and a frame of the screen.
"""

from dataclasses import dataclass
from datetime import datetime

from kaiku.meeting import Meeting
from kaiku.transcribe.whisper import Transcript


@dataclass(frozen=True)
class TimedWord:
    speaker: str
    text: str
    at: float
    end: float


def meeting_start(meeting: Meeting) -> datetime:
    """The earliest start time among the participants and the screen share."""
    starts = [person.started_at for person in meeting.participants]
    if meeting.screen is not None:
        starts.append(meeting.screen.started_at)

    return min(starts)


def offset_seconds(meeting: Meeting, started_at: datetime) -> float:
    """How many seconds after the meeting's start a file began."""
    return (started_at - meeting_start(meeting)).total_seconds()


def build_timeline(meeting: Meeting, transcripts: list[Transcript]) -> list[TimedWord]:
    """Every word from every transcript, in meeting time, in order."""
    starts = {person.name: person.started_at for person in meeting.participants}
    words: list[TimedWord] = []

    for transcript in transcripts:
        offset = offset_seconds(meeting, starts[transcript.speaker])
        for word in transcript.words:
            words.append(
                TimedWord(
                    speaker=transcript.speaker,
                    text=word.text,
                    at=word.start + offset,
                    end=word.end + offset,
                )
            )

    words.sort(key=lambda word: (word.at, word.speaker))

    return words
