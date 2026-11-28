"""The `kaiku` command."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from kaiku.meeting import MeetingError, load_meeting
from kaiku.settings import SettingsError, load_settings
from kaiku.transcribe.whisper import transcribe_meeting


def _process(folder: Path, *, fresh: bool) -> int:
    settings = load_settings()
    meeting = load_meeting(folder)

    count = len(meeting.participants)
    noun = "participant" if count == 1 else "participants"
    names = ", ".join(person.name for person in meeting.participants)
    print(f"Meeting on {meeting.date}: {count} {noun} ({names}).")
    print(f"Screen share: {meeting.screen.video.name}.")

    for transcript in transcribe_meeting(meeting, settings, fresh=fresh):
        words = len(transcript.words)
        print(f"Transcribed {transcript.speaker}: {words} word{'' if words == 1 else 's'}.")

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kaiku", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    process = commands.add_parser("process", help="Process a recorded meeting folder")
    process.add_argument("folder", type=Path)
    process.add_argument(
        "--fresh", action="store_true", help="Transcribe again, ignoring saved transcripts"
    )

    args = parser.parse_args(argv)

    try:
        if args.command == "process":
            return _process(args.folder, fresh=args.fresh)
    except (MeetingError, SettingsError) as error:
        print(f"kaiku: {error}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
