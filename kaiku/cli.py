"""The `kaiku` command."""

import argparse
import asyncio
import shutil
import sys
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from kaiku.clean import RECORDINGS, clean
from kaiku.detect.check import CheckError, check_live_request, check_meeting
from kaiku.detect.requests import write_triggers
from kaiku.detect.trigger import KINDS, find_triggers
from kaiku.frames import Box, FramesError, crop_path, cut_crop, extract_frame, frame_path
from kaiku.handover import Handover, HandoverError, prompt_for_final
from kaiku.joiner.browser import record, until_stopped
from kaiku.joiner.store import MeetingStore
from kaiku.live.chunks import ChunkError, live_model, measure_speed
from kaiku.live.final import live_triggers, match_live, published_parts, restore_published
from kaiku.live.issues import LiveIssues
from kaiku.live.listener import Listener, start_listener
from kaiku.meeting import MeetingError, load_meeting
from kaiku.publish import PublishError, publish
from kaiku.settings import Mode, Purpose, SettingsError, load_settings
from kaiku.sheet import SheetError, open_sheet, set_up
from kaiku.transcribe.timeline import build_timeline
from kaiku.transcribe.whisper import transcribe_meeting


def _process(folder: Path, *, fresh: bool, dry_run: bool) -> int:
    settings = load_settings()
    meeting = load_meeting(folder)

    count = len(meeting.participants)
    noun = "participant" if count == 1 else "participants"
    names = ", ".join(person.name for person in meeting.participants)
    print(f"Meeting on {meeting.date}: {count} {noun} ({names}).")
    screen = meeting.screen.video.name if meeting.screen else "none"
    print(f"Screen share: {screen}. Purpose: {meeting.purpose}.")

    transcripts = transcribe_meeting(meeting, settings, fresh=fresh)
    for transcript in transcripts:
        words = len(transcript.words)
        print(f"Transcribed {transcript.speaker}: {words} word{'' if words == 1 else 's'}.")

    timeline = build_timeline(meeting, transcripts)
    found = find_triggers(timeline, KINDS[meeting.purpose])
    for kind in KINDS[meeting.purpose]:
        count = sum(1 for trigger in found if trigger.kind == kind)
        print(f'Found {count} "Kaiku {kind}" request{"" if count == 1 else "s"}.')

    live = live_triggers(meeting.folder)
    numbered = match_live(found, live)
    if live:
        print(f"Matched against the {len(live)} found during the call.")

    frames: list[Path | None] = []
    for item in numbered:
        trigger = item.trigger
        frame = extract_frame(meeting, trigger.at, frame_path(meeting, item.number))
        frames.append(frame)
        seen = f"frame {frame.name}" if frame else "no screen shared"
        note = "" if item.found else ", found only during the call, so kept"
        what = f"{trigger.kind}, " if meeting.purpose == "business" else ""
        print(f"  {item.number}. {trigger.at:7.1f}s  {trigger.speaker}, {what}{seen}{note}")

    triggers = [item.trigger for item in numbered]
    numbers = [item.number for item in numbered]
    path = write_triggers(meeting.folder, triggers, timeline, frames, numbers)
    print(f"Wrote {path.name}.")

    if not triggers:
        return 0

    if meeting.purpose == "business":
        print("Business meetings are not built yet, so nothing is handed over or opened.")
        return 0

    kept = published_parts(meeting.folder, numbers)
    prompt = prompt_for_final(meeting.folder, settings.turva_path) if live else None
    print("Handing the meeting to Claude in the kaiku session.")
    Handover().hand_over(meeting.folder, settings.turva_path, prompt)
    restore_published(meeting.folder, kept)
    requests = check_meeting(meeting.folder)
    print(f"Claude wrote {len(requests)} good request{'' if len(requests) == 1 else 's'}.")

    for request, frame in zip(requests, frames, strict=True):
        crop = request.get("crop")
        if crop and frame is not None:
            box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
            cut_crop(frame, box, crop_path(meeting, int(request["number"])))

    for done in publish(meeting, settings.issue_repo, dry_run=dry_run):
        print(f"  {'Drafted' if dry_run else 'Published'} {done}")

    return 0


def _speed(folder: Path) -> int:
    settings = load_settings()
    meeting = load_meeting(folder)
    model = live_model(settings)

    for person in meeting.participants:
        speed = measure_speed(person.audio, person.name, folder, settings, model)
        verdict = "keeps up" if speed >= 1 else "falls behind"
        print(
            f"{person.name}: {speed:.1f} seconds of audio per second of work with "
            f"{settings.live_whisper_model}, so one speaker {verdict}."
        )

    return 0


def _sheet_check() -> int:
    settings = load_settings()
    sheet = open_sheet(settings)
    differences = set_up(sheet.worksheet)

    if differences:
        print("The sheet is not as Kaiku expects:", file=sys.stderr)
        for difference in differences:
            print(f"  {difference}", file=sys.stderr)
        return 1

    print(f"The sheet is ready, with {len(sheet.actions())} actions in it.")

    return 0


def _check(folder: Path, live: int | None = None) -> int:
    if live is not None:
        check_live_request(folder, live)
        print(f"Request {live} is good.")
        return 0

    requests = check_meeting(folder)
    print(f"All {len(requests)} request{'' if len(requests) == 1 else 's'} are good.")

    return 0


def _clean(recordings: Path) -> int:
    settings = load_settings()
    deleted = clean(recordings, settings.keep_days, date.today())

    for folder in deleted:
        print(f"Deleted {folder}")
    print(
        f"Deleted {len(deleted)} meeting folder{'' if len(deleted) == 1 else 's'} "
        f"older than {settings.keep_days} days."
    )

    return 0


def choose_mode(setting: Mode, flag: Mode | None) -> Mode:
    """The mode for this run: the flag if one was given, else the setting."""
    return flag if flag is not None else setting


def _join(
    recordings: Path,
    hours: float,
    *,
    dry_run: bool,
    mode: Mode | None = None,
    purpose: Purpose = "dev",
) -> int:
    settings = load_settings()
    link = settings.require_room_link()

    live = choose_mode(settings.mode, mode) == "live"

    now = datetime.now()
    folder = recordings / now.strftime("%Y-%m-%d-%H%M")
    store = MeetingStore(folder=folder, day=now.date(), purpose=purpose)

    print(f"Joining the room for a {purpose} meeting, recording into {folder}.")
    print(f"Touch {folder / 'STOP'} to stop.")
    listening = None
    issues = None
    if live:
        print("Live mode opens each request's issue during the call.")
        issues = LiveIssues(folder, settings, dry_run=dry_run)
        issues_thread = issues.start()
        listening = start_listener(Listener(folder, settings, on_ready=issues.submit))

    try:
        finished = until_stopped(folder / "STOP", hours * 3600)
        seen = asyncio.run(record(link, store, finished=finished))
    finally:
        if listening is not None:
            thread, stop = listening
            stop.set()
            thread.join()
        if issues is not None:
            issues.finish(issues_thread)
    (folder / "STOP").unlink(missing_ok=True)

    if seen == 0:
        shutil.rmtree(folder, ignore_errors=True)
        print("Nobody joined, so nothing was recorded.")
        return 0

    print(f"Recorded {seen} stream{'' if seen == 1 else 's'} into {folder}.")

    result = _process(folder, fresh=False, dry_run=dry_run)
    _clean(recordings)

    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kaiku", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    process = commands.add_parser("process", help="Process a recorded meeting folder")
    process.add_argument("folder", type=Path)
    process.add_argument(
        "--fresh", action="store_true", help="Transcribe again, ignoring saved transcripts"
    )
    process.add_argument(
        "--dry-run", action="store_true", help="Write the issues into the folder, open none"
    )

    speed = commands.add_parser(
        "speed", help="Time the live Whisper model on a recorded meeting's audio"
    )
    speed.add_argument("folder", type=Path)

    check = commands.add_parser("check", help="Check the requests Claude wrote for a meeting")
    check.add_argument("folder", type=Path)
    check.add_argument(
        "--live",
        type=int,
        metavar="N",
        help="Check only request N, written during the meeting, against live/triggers.json",
    )

    commands.add_parser(
        "sheet-check",
        help="Set up an empty business sheet, or check the one in KAIKU_SHEET_ID",
    )

    tidy = commands.add_parser("clean", help="Delete meeting folders past KAIKU_KEEP_DAYS")
    tidy.add_argument("--recordings", type=Path, default=RECORDINGS)

    join = commands.add_parser("join", help="Join the room in KAIKU_ROOM_LINK and record it")
    join.add_argument("--recordings", type=Path, default=RECORDINGS)
    join.add_argument("--hours", type=float, default=3.0, help="Stop after this long at most")
    join.add_argument(
        "--dry-run", action="store_true", help="Write the issues into the folder, open none"
    )
    join.add_argument(
        "--purpose",
        choices=["dev", "business"],
        default="dev",
        help="What the meeting is for: dev opens Turva issues, business fills the sheet too",
    )
    timing = join.add_mutually_exclusive_group()
    timing.add_argument(
        "--live",
        dest="mode",
        action="store_const",
        const="live",
        help="Open issues during the call, overriding KAIKU_MODE",
    )
    timing.add_argument(
        "--after",
        dest="mode",
        action="store_const",
        const="after",
        help="Open issues after the call, overriding KAIKU_MODE",
    )

    args = parser.parse_args(argv)

    try:
        if args.command == "process":
            return _process(args.folder, fresh=args.fresh, dry_run=args.dry_run)
        if args.command == "speed":
            return _speed(args.folder)
        if args.command == "check":
            return _check(args.folder, args.live)
        if args.command == "sheet-check":
            return _sheet_check()
        if args.command == "clean":
            return _clean(args.recordings)
        if args.command == "join":
            return _join(
                args.recordings,
                args.hours,
                dry_run=args.dry_run,
                mode=args.mode,
                purpose=args.purpose,
            )
    except (
        CheckError,
        ChunkError,
        FramesError,
        HandoverError,
        MeetingError,
        PublishError,
        SettingsError,
        SheetError,
    ) as error:
        print(f"kaiku: {error}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
