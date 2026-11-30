"""The `kaiku` command."""

import argparse
import asyncio
import shutil
import sys
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from kaiku.build import clean_builds, start_builds, start_one
from kaiku.builds import BUILDS_FILE, Build, BuildError, builds_root, read_record
from kaiku.business import (
    CHANGES,
    BusinessError,
    business_triggers,
    check_business,
    check_live_business,
    publish_business,
    published_business,
    restore_business,
    write_open_actions,
)
from kaiku.clean import RECORDINGS, clean
from kaiku.detect.check import CheckError, check_live_request, check_meeting
from kaiku.detect.requests import write_triggers
from kaiku.detect.trigger import KINDS, STORY_KINDS, Trigger, find_triggers, story_spans
from kaiku.frames import (
    Box,
    FramesError,
    crop_path,
    cut_crop,
    extract_frame,
    frame_path,
    frame_size,
)
from kaiku.handover import (
    Handover,
    HandoverError,
    prompt_for_business,
    prompt_for_final,
    prompt_for_stories,
)
from kaiku.joiner.browser import record, until_stopped
from kaiku.joiner.store import MeetingStore
from kaiku.live.chunks import ChunkError, live_model, measure_speed
from kaiku.live.final import live_triggers, match_live, published_parts, restore_published
from kaiku.live.issues import LiveIssues
from kaiku.live.listener import Listener, start_listener
from kaiku.meeting import Meeting, MeetingError, load_meeting
from kaiku.private import find_private
from kaiku.publish import PublishError, Runner, checked_gh_runner, gh_runner, publish
from kaiku.repositories import Repositories, load_repositories
from kaiku.settings import Mode, Purpose, Settings, SettingsError, load_settings
from kaiku.sheet import Sheet, SheetError, drive_uploader, load_people, open_sheet, set_up
from kaiku.stories import (
    STORIES_FILE,
    check_live_story,
    check_stories,
    number_stories,
    read_stories,
    story_cuts,
    take_frame,
    tell_stories,
    write_stories,
)
from kaiku.transcribe.timeline import TimedWord, build_timeline
from kaiku.transcribe.whisper import transcribe_meeting
from kaiku.turva_code import TurvaError, fetch, list_files, search, show


def _process(folder: Path, *, fresh: bool, dry_run: bool) -> int:
    settings = load_settings()
    repositories = load_repositories(settings)
    meeting = load_meeting(folder)

    # Checked before the slow work, so a gh that would not use Kaiku's
    # token stops the run now rather than after transcription and Claude.
    if dry_run:
        run = gh_runner(settings.github_token, settings.gh)
    else:
        run = checked_gh_runner(settings.github_token, settings.gh)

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
    found = find_triggers(timeline, KINDS[meeting.purpose], repositories.spoken)
    for kind in KINDS[meeting.purpose]:
        if kind in STORY_KINDS:
            continue
        count = sum(1 for trigger in found if trigger.kind == kind)
        print(f'Found {count} "Kaiku {kind}" request{"" if count == 1 else "s"}.')

    _find_stories(meeting.folder, found, timeline, settings)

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
        named = meeting.purpose == "business" or trigger.kind != "issue"
        what = f"{trigger.kind}, " if named else ""
        print(f"  {item.number}. {trigger.at:7.1f}s  {trigger.speaker}, {what}{seen}{note}")

    triggers = [item.trigger for item in numbered]
    numbers = [item.number for item in numbered]
    cuts = story_cuts(meeting.folder)
    path = write_triggers(meeting.folder, triggers, timeline, frames, numbers, cuts)
    print(f"Wrote {path.name}.")

    frame_of = dict(zip(numbers, frames, strict=True))

    if any(trigger.kind == "issue" for trigger in triggers):
        _hand_over_issues(
            meeting, settings, numbers, frame_of, run, live=bool(live), dry_run=dry_run
        )

    if meeting.purpose == "business":
        _hand_over_business(meeting, settings, frame_of, dry_run=dry_run)

    if (meeting.folder / STORIES_FILE).is_file():
        _hand_over_stories(meeting, settings)
        _start_builds(meeting.folder, settings, repositories, dry_run=dry_run)

    return 0


def _find_stories(
    folder: Path, found: Sequence[Trigger], timeline: list[TimedWord], settings: Settings
) -> None:
    """Write what each user story heard, and say what was found and what was ignored."""
    spans, notes = story_spans(found, timeline, settings.builders)
    stories, empty = tell_stories(spans, timeline)
    stories = number_stories(folder, stories)
    notes = sorted([*notes, *empty], key=lambda note: note.at)

    print(f"Found {len(stories)} user stor{'y' if len(stories) == 1 else 'ies'}.")
    for note in notes:
        print(f"  Ignored {note.kind} at {note.at:.1f}s from {note.speaker}: {note.reason}.")

    path = write_stories(folder, stories, notes)
    if path is None:
        return

    kept = len(read_stories(folder)) - len(stories)
    if kept:
        print(f"Kept {kept} found earlier, but not this time.")
    print(f"Wrote {path.name}.")


def _turva(action: str, what: str) -> int:
    """Read Turva's main, in the checkout the settings name."""
    checkout = load_settings().turva_path

    if action == "fetch":
        fetch(checkout)
        print("Fetched Turva.")
    elif action == "list":
        print(list_files(checkout), end="")
    elif action == "search":
        print(search(checkout, what) or "Nothing was found.\n", end="")
    else:
        print(show(checkout, what), end="")

    return 0


def _cut_crops(
    meeting: Meeting, items: list[dict[str, Any]], frame_of: dict[int, Path | None]
) -> None:
    """Cut each request's or action's crop from its frame, where it has both."""
    for item in items:
        number = int(item["number"])
        crop = item.get("crop")
        frame = frame_of.get(number)
        if crop and frame is not None:
            box = Box(x=crop["x"], y=crop["y"], width=crop["width"], height=crop["height"])
            cut_crop(frame, box, crop_path(meeting, number))


def _hand_over_issues(
    meeting: Meeting,
    settings: Settings,
    numbers: list[int],
    frame_of: dict[int, Path | None],
    run: Runner,
    *,
    live: bool,
    dry_run: bool,
) -> None:
    kept = published_parts(meeting.folder, numbers)
    prompt = prompt_for_final(meeting.folder, settings.turva_path) if live else None
    print('Handing the "Kaiku issue" requests to Claude in the kaiku session.')
    Handover().hand_over(meeting.folder, settings.turva_path, prompt)
    restore_published(meeting.folder, kept)
    requests = check_meeting(meeting.folder)
    print(f"Claude wrote {len(requests)} good request{'' if len(requests) == 1 else 's'}.")

    _cut_crops(meeting, requests, frame_of)

    for done in publish(meeting, settings.issue_repo, dry_run=dry_run, run=run):
        print(f"  {'Drafted' if dry_run else 'Published'} {done}")


def _open_sheet_for(settings: Settings, *, dry_run: bool) -> Sheet | None:
    """The sheet, or None in a dry run that cannot reach it, which then reads no open actions."""
    try:
        return open_sheet(settings)
    except SheetError as error:
        if not dry_run:
            raise
        print(f"The sheet is not reachable, so no open actions are read: {error}")
        return None


def _hand_over_business(
    meeting: Meeting,
    settings: Settings,
    frame_of: dict[int, Path | None],
    *,
    dry_run: bool,
) -> None:
    sheet = _open_sheet_for(settings, dry_run=dry_run)
    open_actions = sheet.open_actions() if sheet is not None else []
    raised = business_triggers(meeting.folder)

    if not raised and not open_actions:
        print("No actions were raised, and none are open, so the sheet is left as it is.")
        return

    kept, applied = published_business(meeting.folder)
    write_open_actions(meeting.folder, open_actions)
    print(
        f"Handing the actions, and {len(open_actions)} open ones, to Claude in the kaiku session."
    )
    Handover().hand_over(meeting.folder, settings.turva_path, prompt_for_business(meeting.folder))
    restore_business(meeting.folder, kept, applied)

    people = load_people(settings.people)
    actions, ticks = check_business(meeting.folder, people)
    action_count = f"{len(actions)} action{'' if len(actions) == 1 else 's'}"
    tick_count = f"{len(ticks)} tick{'' if len(ticks) == 1 else 's'}"
    print(f"Claude wrote {action_count} and {tick_count}.")

    _cut_crops(meeting, actions, frame_of)

    uploader = drive_uploader(settings)
    for change in publish_business(meeting, sheet, people, uploader=uploader, dry_run=dry_run):
        print(f"  {change}")
    if dry_run:
        print(f"Wrote the changes into {CHANGES} instead of the sheet.")


def _hand_over_stories(meeting: Meeting, settings: Settings) -> None:
    """Have Claude write each user story. They stay in the folder: nothing publishes them."""
    print("Handing the user stories to Claude in the kaiku session.")
    Handover().hand_over(meeting.folder, settings.turva_path, prompt_for_stories(meeting.folder))

    written = check_stories(meeting.folder)
    print(f"Claude wrote {len(written)} good user stor{'y' if len(written) == 1 else 'ies'}.")


def describe_build(build: Build) -> str:
    """One line on where a build has got to."""
    story, where = f"User story {build.story}", Path(build.worktree).name

    if build.state == "accepted":
        return f"{story} is to be built in {build.repository}."
    if build.state == "refused":
        return f"{story} will not be built: {build.reason}."
    if build.state == "started" and not build.reason:
        return f"{story} is being built in {where}, as build {build.id}."
    if build.state == "started":
        return f"{story} was handed to {where}, as build {build.id}: {build.reason}."

    if build.state == "waiting":
        return f"{story} is waiting in {where}: {build.reason}."

    return f"{story} was not built: {build.reason or 'it was stopped before it was sent'}."


def _start_builds(
    folder: Path, settings: Settings, repositories: Repositories, *, dry_run: bool
) -> None:
    """Start each story's build and carry on. One that fails never fails the meeting."""
    builds = start_builds(folder, RECORDINGS, settings, repositories.checkouts, dry_run=dry_run)

    for build in builds:
        print(f"  {describe_build(build)}")
        if build.state in ("failed", "waiting"):
            print(f"    To try again: kaiku build {folder} {build.story}")
    print(f"Wrote {BUILDS_FILE}.")
    if dry_run:
        print("This is a dry run, so no build was started.")


def _build(folder: Path, number: int) -> int:
    settings = load_settings()
    checkouts = load_repositories(settings).checkouts
    build = start_one(folder, number, RECORDINGS, settings, checkouts)
    print(describe_build(build))

    return 0 if build.state == "started" else 1


def _check_build(id: str) -> int:
    settings = load_settings()
    record = read_record(id, builds_root())
    findings, searched = find_private(record, load_people(settings.people))
    files = f"{searched} changed file{'' if searched == 1 else 's'}"

    if findings:
        count = f"{len(findings)} possible private detail{'' if len(findings) == 1 else 's'}"
        print(f"Found {count} in {files}:")
        for finding in findings:
            print(f"  {finding}")
        return 1

    print(
        f"Found no name or recording path that Kaiku knows in {files}. "
        "It cannot find what it does not know, so a person must still review them."
    )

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


def _gh_check() -> int:
    settings = load_settings()
    if not settings.github_token:
        print(f"KAIKU_GITHUB_TOKEN is empty, so {settings.gh} uses its own sign-in.")
        return 0

    checked_gh_runner(settings.github_token, settings.gh)
    print(f"{settings.gh} uses KAIKU_GITHUB_TOKEN.")

    return 0


def _check(
    folder: Path, live: int | None = None, *, business: bool = False, stories: bool = False
) -> int:
    if stories and live is not None:
        check_live_story(folder, live)
        print(f"User story {live} is good.")
        return 0

    if stories:
        count = len(check_stories(folder))
        print("The user story is good." if count == 1 else f"All {count} user stories are good.")
        return 0

    if business and live is not None:
        settings = load_settings()
        check_live_business(folder, live, load_people(settings.people))
        print(f"Trigger {live} is good.")
        return 0

    if business:
        settings = load_settings()
        actions, ticks = check_business(folder, load_people(settings.people))
        print(f"All {len(actions)} actions and {len(ticks)} ticks are good.")
        return 0

    if live is not None:
        check_live_request(folder, live)
        print(f"Request {live} is good.")
        return 0

    requests = check_meeting(folder)
    print(f"All {len(requests)} request{'' if len(requests) == 1 else 's'} are good.")

    return 0


def _frame(folder: Path, story: int, seconds: float) -> int:
    frame = take_frame(folder, RECORDINGS, story, seconds)
    if frame is None:
        print(f"No screen was being shared at {seconds:g}s, so nothing was saved.")
        return 0

    width, height = frame_size(frame)
    print(f"{frame} ({width} by {height} pixels)")

    return 0


def _clean(recordings: Path) -> int:
    settings = load_settings()
    cleaned = clean(recordings, settings.keep_days, date.today())

    for item in cleaned:
        if item.kept_stories:
            print(f"Emptied {item.folder}, and kept its user stories")
        else:
            print(f"Deleted {item.folder}")
    print(
        f"Cleaned up {len(cleaned)} meeting folder{'' if len(cleaned) == 1 else 's'} "
        f"older than {settings.keep_days} days."
    )

    builds = clean_builds(builds_root(), settings.keep_days, date.today())
    if builds:
        print(f"Deleted {len(builds)} old build record{'' if len(builds) == 1 else 's'}.")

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

    repositories = load_repositories(settings)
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
        if purpose == "business":
            # Read once, so a live "Kaiku done" can only tick an action that was
            # open when the meeting began, or that was added during it.
            folder.mkdir(parents=True, exist_ok=True)
            issues.sheet = _open_sheet_for(settings, dry_run=dry_run)
            issues.uploader = drive_uploader(settings)
            open_actions = issues.sheet.open_actions() if issues.sheet is not None else []
            write_open_actions(folder, open_actions)
            print(f"Live mode also writes actions to the sheet, with {len(open_actions)} open.")
        issues_thread = issues.start()
        # A story is not a request: the listener finds it apart from them.
        kinds = tuple(kind for kind in KINDS[purpose] if kind not in STORY_KINDS)
        listener = Listener(
            folder,
            settings,
            on_ready=issues.submit,
            kinds=kinds,
            on_story=issues.submit,
            spoken=repositories.spoken,
        )
        listening = start_listener(listener)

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
        help="Check only request N, or story N, written during the meeting, against live/",
    )
    what = check.add_mutually_exclusive_group()
    what.add_argument(
        "--business",
        action="store_true",
        help="Check the actions and ticks of a business meeting instead",
    )
    what.add_argument(
        "--stories",
        action="store_true",
        help="Check the user stories instead",
    )

    frame = commands.add_parser(
        "frame", help="Save what was on screen at one moment in a user story"
    )
    frame.add_argument("folder", type=Path)
    frame.add_argument("story", type=int, help="The story's number")
    frame.add_argument("seconds", type=float, help="The meeting time, inside the story")

    build = commands.add_parser(
        "build", help="Start a user story's build that failed or is waiting"
    )
    build.add_argument("folder", type=Path)
    build.add_argument("story", type=int, help="The story's number")

    check_build = commands.add_parser(
        "check-build",
        help="Look for private details Kaiku knows in what a build has changed",
    )
    check_build.add_argument("id", help="The build's id")

    turva = commands.add_parser("turva", help="Read the code on Turva's main, and change nothing")
    reading = turva.add_subparsers(dest="action", required=True)
    reading.add_parser("fetch", help="Bring the checkout's origin/main up to date")
    reading.add_parser("list", help="List every file")
    find = reading.add_parser("search", help="Find the lines holding exactly this text")
    find.add_argument("what", metavar="text")
    one = reading.add_parser("show", help="Print one file")
    one.add_argument("what", metavar="path")

    commands.add_parser(
        "sheet-check",
        help="Set up an empty business sheet, or check the one in KAIKU_SHEET_ID",
    )

    commands.add_parser(
        "gh-check",
        help="Check that gh, or the one in KAIKU_GH, uses KAIKU_GITHUB_TOKEN",
    )

    tidy = commands.add_parser(
        "clean", help="Delete what is past KAIKU_KEEP_DAYS, keeping written stories"
    )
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
            return _check(args.folder, args.live, business=args.business, stories=args.stories)
        if args.command == "frame":
            return _frame(args.folder, args.story, args.seconds)
        if args.command == "build":
            return _build(args.folder, args.story)
        if args.command == "check-build":
            return _check_build(args.id)
        if args.command == "turva":
            return _turva(args.action, getattr(args, "what", ""))
        if args.command == "sheet-check":
            return _sheet_check()
        if args.command == "gh-check":
            return _gh_check()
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
        BuildError,
        BusinessError,
        CheckError,
        ChunkError,
        FramesError,
        HandoverError,
        MeetingError,
        PublishError,
        SettingsError,
        SheetError,
        TurvaError,
    ) as error:
        print(f"kaiku: {error}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
