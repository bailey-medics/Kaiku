"""The `kaiku` command."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from kaiku.meeting import MeetingError, load_meeting
from kaiku.settings import SettingsError, load_settings


def _process(folder: Path) -> int:
    load_settings()
    meeting = load_meeting(folder)

    count = len(meeting.participants)
    noun = "participant" if count == 1 else "participants"
    names = ", ".join(person.name for person in meeting.participants)
    print(f"Meeting on {meeting.date}: {count} {noun} ({names}).")
    print(f"Screen share: {meeting.screen.video.name}.")

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kaiku", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    process = commands.add_parser("process", help="Process a recorded meeting folder")
    process.add_argument("folder", type=Path)

    args = parser.parse_args(argv)

    try:
        if args.command == "process":
            return _process(args.folder)
    except (MeetingError, SettingsError) as error:
        print(f"kaiku: {error}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
