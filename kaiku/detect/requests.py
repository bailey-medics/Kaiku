"""triggers.json: everything Claude needs about each "Kaiku issue", in one file."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from kaiku.detect.trigger import Trigger
from kaiku.frames import frame_size
from kaiku.transcribe.timeline import TimedWord

TRIGGERS_FILE = "triggers.json"


@dataclass(frozen=True)
class Line:
    """One speaker's run of words, with the time it began."""

    speaker: str
    at: float
    text: str


def window(timeline: list[TimedWord], start: float, stop: float | None) -> list[TimedWord]:
    """The words from start up to, but not including, stop."""
    return [word for word in timeline if word.at >= start and (stop is None or word.at < stop)]


def as_lines(words: list[TimedWord]) -> list[Line]:
    """Words grouped into lines, a new line each time the speaker changes."""
    lines: list[Line] = []
    texts: list[str] = []

    for word in words:
        if lines and lines[-1].speaker == word.speaker:
            texts.append(word.text)
            lines[-1] = Line(lines[-1].speaker, lines[-1].at, " ".join(texts))
        else:
            texts = [word.text]
            lines.append(Line(word.speaker, word.at, word.text))

    return lines


def write_triggers(
    folder: Path,
    triggers: list[Trigger],
    timeline: list[TimedWord],
    frames: Sequence[Path | None],
    numbers: Sequence[int] | None = None,
    cuts: Sequence[float] = (),
) -> Path:
    """Write triggers.json, with each window stopping at the next trigger or cut.

    The cuts are when stories are known to have begun, even those this pass
    missed, so a story's private words never go into a request before it.

    The triggers are numbered 1, 2, 3 in order unless numbers are given, as
    after a live meeting, where they keep the live pass's numbers. A trigger
    said while no screen was shared has a null frame and frame_size.
    """
    entries = []
    given = list(numbers) if numbers is not None else list(range(1, len(triggers) + 1))

    for i, trigger in enumerate(triggers):
        number = given[i]
        ends = [later.at for later in triggers[i + 1 : i + 2]]
        ends += [at for at in cuts if at > trigger.at]
        stop = min(ends, default=None)
        lines = as_lines(window(timeline, trigger.at, stop))
        frame = frames[i]
        size = list(frame_size(frame)) if frame is not None else None
        entries.append(
            {
                "number": number,
                "at": round(trigger.at, 2),
                "speaker": trigger.speaker,
                "heard": trigger.heard,
                "kind": trigger.kind,
                "frame": str(frame.relative_to(folder)) if frame is not None else None,
                "frame_size": size,
                "lines": [
                    {"speaker": line.speaker, "at": round(line.at, 2), "text": line.text}
                    for line in lines
                ],
            }
        )

    path = folder / TRIGGERS_FILE
    path.write_text(json.dumps(entries, indent=1), encoding="utf-8")

    return path
