"""Tests for kaiku.stories."""

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from kaiku.business import publish_business
from kaiku.detect.check import CheckError
from kaiku.detect.trigger import KINDS, StoryNote, find_triggers, story_spans
from kaiku.frames import FramesError, frame_size
from kaiku.publish import publish
from kaiku.stories import (
    HEADINGS,
    STORIES_FILE,
    check_stories,
    number_stories,
    story_lines,
    story_path,
    take_frame,
    tell_stories,
    write_live_story,
    write_stories,
)
from kaiku.transcribe.timeline import TimedWord
from tests.test_business import DONE, business_folder
from tests.test_publish import FakeGh, meeting


def words(speaker: str, text: str, start: float = 0.0) -> list[TimedWord]:
    return [
        TimedWord(speaker=speaker, text=word, at=start + i, end=start + i + 0.5)
        for i, word in enumerate(text.split())
    ]


def write(folder: Path, timeline: list[TimedWord], starters: tuple[str, ...] = ("Ana",)) -> Any:
    """Write the timeline's stories, and read the file back, or None with no file."""
    timeline = sorted(timeline, key=lambda word: word.at)
    spans, notes = story_spans(find_triggers(timeline, KINDS["dev"]), timeline, starters)
    stories, empty = tell_stories(spans, timeline)
    path = write_stories(folder, number_stories(folder, stories), [*notes, *empty])

    return json.loads(path.read_text(encoding="utf-8")) if path is not None else None


def test_a_story_holds_what_everybody_said_inside_it(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build") + words("Cy", "I use paper", 10.0)
    timeline += words("Ana", "why", 15.0) + words("Ana", "Kaiku stop user story build", 20.0)

    assert write(tmp_path, timeline) == {
        "stories": [
            {
                "number": 1,
                "started_by": "Ana",
                "repository": "turva",
                "at": 0.0,
                "starts_at": 4.5,
                "ends_at": 20.0,
                "ended": "stopped",
                "lines": [
                    {"speaker": "Cy", "at": 10.0, "text": "I use paper"},
                    {"speaker": "Ana", "at": 15.0, "text": "why"},
                ],
            }
        ],
        "ignored": [],
    }


def test_one_long_line_is_cut_at_the_start_and_at_the_stop(tmp_path: Path) -> None:
    said = "secret before Kaiku start user story build inside Kaiku stop user story secret after"

    written = write(tmp_path, words("Ana", said))

    assert [line["text"] for line in written["stories"][0]["lines"]] == ["inside"]


def test_nothing_anybody_else_said_outside_the_phrases_is_kept(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build", 10.0)
    timeline += words("Ana", "Kaiku stop user story build", 30.0)
    timeline += words("Cy", "before", 5.0) + words("Cy", "during", 12.2)
    timeline += words("Cy", "inside", 20.0) + words("Cy", "stopping", 31.2)
    timeline += words("Cy", "after", 40.0)

    written = write(tmp_path, timeline)

    assert [line["text"] for line in written["stories"][0]["lines"]] == ["inside"]


def test_a_story_with_no_stop_keeps_the_last_word(tmp_path: Path) -> None:
    timeline = words("Ana", "Kaiku start user story build")
    timeline.append(TimedWord("Cy", "bye", at=9.0, end=9.0))

    story = write(tmp_path, timeline)["stories"][0]

    assert story["ended"] == "session ended"
    assert [line["text"] for line in story["lines"]] == ["bye"]


def test_an_issue_inside_a_story_stays_in_its_lines(tmp_path: Path) -> None:
    said = "Kaiku start user story build Kaiku issue make it blue Kaiku stop user story"

    written = write(tmp_path, words("Ana", said))

    assert written["stories"][0]["lines"][0]["text"] == "Kaiku issue make it blue"


def test_what_was_ignored_is_written_beside_the_stories(tmp_path: Path) -> None:
    timeline = words("Cy", "Kaiku start user story build")
    timeline += words("Ana", "Kaiku start user story build hello", 10.0)

    written = write(tmp_path, timeline)

    assert written["ignored"] == [
        {
            "speaker": "Cy",
            "at": 0.0,
            "kind": "story-start",
            "reason": "not allowed to start a story",
        }
    ]


def test_a_story_in_which_nothing_was_said_is_noted_and_not_told() -> None:
    timeline = words("Ana", "Kaiku start user story build Kaiku stop user story")
    spans, _ = story_spans(find_triggers(timeline, KINDS["dev"]), timeline, ("Ana",))

    assert tell_stories(spans, timeline) == (
        [],
        [StoryNote("Ana", 0.0, "story-start", "nothing was said")],
    )


def test_with_no_stories_there_is_no_file_not_even_an_old_one(tmp_path: Path) -> None:
    (tmp_path / STORIES_FILE).write_text('{"stories": [], "ignored": []}', encoding="utf-8")

    assert write(tmp_path, words("Ana", "hello there")) is None
    assert not (tmp_path / STORIES_FILE).exists()


def test_with_nobody_allowed_to_start_one_there_are_no_stories(tmp_path: Path) -> None:
    said = words("Ana", "Kaiku start user story build hello")

    assert write(tmp_path, said, starters=()) is None


GOOD = "# Home visits\n\n" + "\n\n".join(f"## {h}\n\nNothing was said." for h in HEADINGS)


def story_folder(folder: Path, stories: dict[int, str], numbers: tuple[int, ...] = (1,)) -> Path:
    """A meeting folder whose stories.json has the numbers, and whose stories/ has the files."""
    content = {"stories": [{"number": n} for n in numbers], "ignored": []}
    (folder / STORIES_FILE).write_text(json.dumps(content), encoding="utf-8")
    (folder / "stories").mkdir()
    for number, text in stories.items():
        story_path(folder, number).write_text(text, encoding="utf-8")

    return folder


def test_a_good_story_for_each_number_passes(tmp_path: Path) -> None:
    folder = story_folder(tmp_path, {1: GOOD, 3: GOOD}, numbers=(1, 3))

    assert check_stories(folder) == [story_path(folder, 1), story_path(folder, 3)]


def test_a_missing_story_is_named(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match=r"stories/2\.md is missing"):
        check_stories(story_folder(tmp_path, {1: GOOD}, numbers=(1, 2)))


def test_a_story_that_was_not_heard_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match=r"stories/2\.md is not a story"):
        check_stories(story_folder(tmp_path, {1: GOOD, 2: GOOD}))


@pytest.mark.parametrize("heading", HEADINGS)
def test_a_missing_heading_is_named(tmp_path: Path, heading: str) -> None:
    text = GOOD.replace(f"## {heading}\n", "")

    with pytest.raises(CheckError, match=f'"## {heading}" is missing'):
        check_stories(story_folder(tmp_path, {1: text}))


def test_a_heading_with_nothing_under_it_is_named(tmp_path: Path) -> None:
    text = GOOD.replace("## User stories\n\nNothing was said.", "## User stories\n")

    with pytest.raises(CheckError, match='"## User stories" has nothing under it'):
        check_stories(story_folder(tmp_path, {1: text}))


@pytest.mark.parametrize("extra", ["## What to build\n\nAn app.", "## User stories\n\nAgain."])
def test_an_extra_or_repeated_heading_is_refused(tmp_path: Path, extra: str) -> None:
    with pytest.raises(CheckError, match="only the six headings"):
        check_stories(story_folder(tmp_path, {1: f"{GOOD}\n\n{extra}"}))


def test_headings_out_of_order_are_refused(tmp_path: Path) -> None:
    body = "\n\n".join(f"## {h}\n\nNothing was said." for h in reversed(HEADINGS))

    with pytest.raises(CheckError, match="in order"):
        check_stories(story_folder(tmp_path, {1: f"# Home visits\n\n{body}"}))


@pytest.mark.parametrize("text", ["", GOOD.removeprefix("# Home visits\n\n"), f"# \n{GOOD}"])
def test_a_story_without_a_title_is_refused(tmp_path: Path, text: str) -> None:
    with pytest.raises(CheckError, match="must open with a title"):
        check_stories(story_folder(tmp_path, {1: text}))


def test_a_meeting_with_no_stories_says_so(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="has no user stories"):
        check_stories(tmp_path)


def test_the_procedure_gives_the_headings_the_check_looks_for(tmp_path: Path) -> None:
    procedure = Path(__file__).resolve().parent.parent / "procedure-story.md"
    example = procedure.read_text(encoding="utf-8").split("```markdown\n")[1].split("```")[0]

    check_stories(story_folder(tmp_path, {1: example}))


def guard_stories(folder: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Put a private story in the folder, and list each time anything opens it."""
    story_folder(folder, {1: "private"})
    opened: list[str] = []
    real_open = io.open

    def watched(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, str | Path):
            path = Path(file)
            if path.name == STORIES_FILE or path.parent.name == "stories":
                opened.append(str(path))

        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("io.open", watched)

    return opened


def test_the_guard_sees_a_story_being_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = guard_stories(tmp_path, monkeypatch)

    story_path(tmp_path, 1).read_text(encoding="utf-8")

    assert opened == [str(story_path(tmp_path, 1))]


@pytest.mark.parametrize("dry_run", [True, False])
def test_publishing_issues_never_opens_a_story(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dry_run: bool
) -> None:
    held = meeting(tmp_path)
    opened = guard_stories(tmp_path, monkeypatch)
    gh = FakeGh()

    publish(held, "example/turva", dry_run=dry_run, run=gh)

    assert opened == []
    assert "stories" not in json.dumps([call[1:] for call in gh.calls]).replace(str(tmp_path), "")


@pytest.mark.parametrize("dry_run", [True, False])
def test_filling_the_sheet_never_opens_a_story(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dry_run: bool
) -> None:
    held, sheet, _ = business_folder(tmp_path, ticks=[DONE])
    opened = guard_stories(tmp_path, monkeypatch)

    publish_business(held, sheet, {"Bo": "Bo B"}, uploader=None, dry_run=dry_run)

    assert opened == []


def test_each_sentence_is_a_line_with_its_own_time() -> None:
    lines = story_lines(words("Cy", "I use paper. As you can see here. Why? Habit"))

    assert [(line.at, line.text) for line in lines] == [
        (0.0, "I use paper."),
        (3.0, "As you can see here."),
        (8.0, "Why?"),
        (9.0, "Habit"),
    ]


def test_a_long_sentence_is_cut_after_fifteen_words() -> None:
    lines = story_lines(words("Cy", " ".join(["word"] * 32)))

    assert [(line.at, len(line.text.split())) for line in lines] == [
        (0.0, 15),
        (15.0, 15),
        (30.0, 2),
    ]


def test_a_change_of_speaker_starts_a_new_line() -> None:
    lines = story_lines(
        words("Cy", "I use") + words("Ana", "what", 5.0) + words("Cy", "paper", 6.0)
    )

    assert [(line.speaker, line.text) for line in lines] == [
        ("Cy", "I use"),
        ("Ana", "what"),
        ("Cy", "paper"),
    ]


def recorded(recordings: Path, *, screen: bool = True) -> Path:
    """A meeting folder in recordings/, with story 1 from 1 to 3 seconds, and a real WebM."""
    folder = recordings / "2026-12-04-1400"
    folder.mkdir(parents=True)
    started = "2026-12-04T14:00:00Z"
    (folder / "ana.webm").write_bytes(b"audio")
    manifest: dict[str, Any] = {
        "date": "2026-12-04",
        "participants": [{"name": "Ana", "audio": "ana.webm", "started_at": started}],
    }
    if screen:
        source = "testsrc=size=320x240:rate=5:duration=4"
        command = ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", source]
        subprocess.run([*command, "-c:v", "libvpx", str(folder / "screen.webm")], check=True)
        manifest["screen"] = {"video": "screen.webm", "started_at": started}

    (folder / "meeting.json").write_text(json.dumps(manifest), encoding="utf-8")
    story = {"number": 1, "starts_at": 1.0, "ends_at": 3.0}
    content = json.dumps({"stories": [story], "ignored": []})
    (folder / STORIES_FILE).write_text(content, encoding="utf-8")

    return folder


def test_frames_are_taken_from_a_real_recording_and_numbered(tmp_path: Path) -> None:
    folder = recorded(tmp_path / "recordings")

    first = take_frame(folder, tmp_path / "recordings", 1, 1.0)
    second = take_frame(folder, tmp_path / "recordings", 1, 3.0)

    assert first == folder / "story-frames" / "1-1.png"
    assert second == folder / "story-frames" / "1-2.png"
    assert frame_size(first) == frame_size(second) == (320, 240)
    assert not (folder / "stories").exists()


def test_with_no_screen_shared_nothing_is_saved(tmp_path: Path) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)

    assert take_frame(folder, tmp_path / "recordings", 1, 2.0) is None
    assert not (folder / "story-frames").exists()


@pytest.mark.parametrize("at", [0.9, 3.1, -1.0, float("nan"), float("inf")])
def test_a_time_outside_the_story_is_refused(tmp_path: Path, at: float) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)

    with pytest.raises(FramesError, match="outside story 1"):
        take_frame(folder, tmp_path / "recordings", 1, at)


def test_a_story_the_meeting_does_not_have_is_refused(tmp_path: Path) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)

    with pytest.raises(FramesError, match="no user story 2"):
        take_frame(folder, tmp_path / "recordings", 2, 2.0)


def test_a_folder_that_is_not_directly_inside_recordings_is_refused(tmp_path: Path) -> None:
    recordings = tmp_path / "recordings"
    recordings.mkdir()
    outside = recorded(tmp_path / "elsewhere")
    deeper = recorded(recordings / "deeper")
    (recordings / "link").symlink_to(outside)
    (recordings / "empty").mkdir()
    climbing = recordings / ".." / "elsewhere" / outside.name

    for folder in (outside, deeper, recordings / "link", recordings / "empty", climbing):
        with pytest.raises(FramesError, match="is not a meeting folder"):
            take_frame(folder, recordings, 1, 2.0)

    assert not (outside / "story-frames").exists()


def test_a_frames_folder_that_is_a_link_is_refused(tmp_path: Path) -> None:
    folder = recorded(tmp_path / "recordings", screen=False)
    (tmp_path / "away").mkdir()
    (folder / "story-frames").symlink_to(tmp_path / "away")

    with pytest.raises(FramesError, match="is a link"):
        take_frame(folder, tmp_path / "recordings", 1, 2.0)


SHOWN = "![The form](../story-frames/1-1.png)\n\nOn screen: a form with three boxes."


def with_frame(folder: Path, shown: str, *frames: str) -> Path:
    """A meeting whose one story shows the text given, with the frames named."""
    (folder / "story-frames").mkdir()
    for frame in frames:
        (folder / "story-frames" / frame).write_bytes(b"png")
    text = GOOD.replace("Nothing was said.", shown, 1)

    return story_folder(folder, {1: text})


def test_a_frame_that_exists_and_is_described_passes(tmp_path: Path) -> None:
    check_stories(with_frame(tmp_path, SHOWN, "1-1.png"))


def test_a_frame_that_does_not_exist_is_named(tmp_path: Path) -> None:
    with pytest.raises(CheckError, match=r"story-frames/1-1\.png does not exist"):
        check_stories(with_frame(tmp_path, SHOWN))


def test_another_storys_frame_is_refused(tmp_path: Path) -> None:
    shown = SHOWN.replace("1-1.png", "2-1.png")

    with pytest.raises(CheckError, match=r"2-1\.png belongs to story 2"):
        check_stories(with_frame(tmp_path, shown, "2-1.png"))


@pytest.mark.parametrize(
    "shown",
    [
        SHOWN.split("\n")[0],
        SHOWN.replace("On screen: a form with three boxes.", "On screen:"),
        SHOWN.replace("On screen: a form", "A form"),
        SHOWN.replace("The form", " "),
    ],
)
def test_a_frame_without_its_description_is_refused(tmp_path: Path, shown: str) -> None:
    with pytest.raises(CheckError, match="says what it shows"):
        check_stories(with_frame(tmp_path, shown, "1-1.png"))


@pytest.mark.parametrize(
    "shown",
    [
        f"See {SHOWN}",
        "![A picture](https://example.invalid/a.png)\n\nOn screen: a form.",
        "![A frame](../frames/1.png)\n\nOn screen: a form.",
        "[The form](../story-frames/1-1.png)",
    ],
)
def test_any_other_picture_or_link_to_a_frame_is_refused(tmp_path: Path, shown: str) -> None:
    with pytest.raises(CheckError, match="on a line of its own"):
        check_stories(with_frame(tmp_path, shown, "1-1.png"))


def test_the_procedures_example_of_a_frame_passes(tmp_path: Path) -> None:
    procedure = Path(__file__).resolve().parent.parent / "procedure-story.md"
    example = procedure.read_text(encoding="utf-8").split("```markdown\n")[2].split("```")[0]

    check_stories(with_frame(tmp_path, example.strip(), "1-1.png"))


def told(at: float, text: str, speaker: str = "Ana") -> list[TimedWord]:
    """A whole story, started at the time given."""
    said = f"Kaiku start user story build {text} Kaiku stop user story"

    return words(speaker, said, at)


def numbers(written: Any) -> list[tuple[int, str]]:
    return [(story["number"], story["lines"][0]["text"]) for story in written["stories"]]


def test_a_later_run_that_finds_an_earlier_story_keeps_the_numbers(tmp_path: Path) -> None:
    assert numbers(write(tmp_path, told(100.0, "second"))) == [(1, "second")]

    written = write(tmp_path, told(10.0, "first") + told(103.0, "second"))

    assert numbers(written) == [(2, "first"), (1, "second")]


def test_a_story_too_far_away_or_by_somebody_else_is_a_new_one(tmp_path: Path) -> None:
    write(tmp_path, told(100.0, "one"))

    later = write(tmp_path, told(200.0, "two"))
    other = write(tmp_path, told(400.0, "three", "Bo"), starters=("Ana", "Bo"))

    assert numbers(later) == [(1, "one"), (2, "two")]
    assert numbers(other) == [(1, "one"), (2, "two"), (3, "three")]


def test_the_nearest_known_story_is_the_one_matched(tmp_path: Path) -> None:
    near = [
        {"number": 1, "started_by": "Ana", "at": 96.0},
        {"number": 2, "started_by": "Ana", "at": 101.0},
    ]
    (tmp_path / "story-numbers.json").write_text(json.dumps(near), encoding="utf-8")

    assert numbers(write(tmp_path, told(100.0, "hi"))) == [(2, "hi")]


def test_a_story_not_found_again_is_kept_as_it_was(tmp_path: Path) -> None:
    write(tmp_path, told(100.0, "kept"))
    (tmp_path / "stories").mkdir()
    story_path(tmp_path, 1).write_text(GOOD, encoding="utf-8")

    assert numbers(write(tmp_path, words("Ana", "hello"))) == [(1, "kept")]
    assert story_path(tmp_path, 1).is_file()


def test_a_story_now_part_of_another_is_retired_and_its_number_not_reused(tmp_path: Path) -> None:
    write(tmp_path, told(10.0, "one") + told(100.0, "two"))
    (tmp_path / "stories").mkdir()
    story_path(tmp_path, 2).write_text("the second", encoding="utf-8")

    # This time the first story's stop and the second one's start are missed.
    whole = words("Ana", "Kaiku start user story build one two", 10.0)
    whole += words("Ana", "Kaiku stop user story", 110.0)
    merged = write(tmp_path, whole)
    later = write(tmp_path, whole + told(300.0, "three"))

    assert numbers(merged) == [(1, "one two")]
    assert numbers(later) == [(1, "one two"), (3, "three")]
    assert not story_path(tmp_path, 2).exists()
    assert (tmp_path / "live" / "story-2.md").read_text(encoding="utf-8") == "the second"


def test_the_final_pass_keeps_the_numbers_and_stories_from_the_call(tmp_path: Path) -> None:
    timeline = told(100.0, "heard live") + told(200.0, "only live")
    spans, _ = story_spans(find_triggers(timeline, KINDS["dev"]), timeline, ("Ana",))
    live, _ = tell_stories(spans, timeline)
    for story in number_stories(tmp_path, live):
        write_live_story(tmp_path, story)

    written = write(tmp_path, told(10.0, "missed live") + told(102.0, "heard better"))

    assert numbers(written) == [(3, "missed live"), (1, "heard better"), (2, "only live")]


def test_frames_can_be_taken_during_the_call(tmp_path: Path) -> None:
    folder = recorded(tmp_path / "recordings")
    (folder / "live").mkdir()
    (folder / STORIES_FILE).rename(folder / "live" / STORIES_FILE)

    assert take_frame(folder, tmp_path / "recordings", 1, 2.0) is not None


def test_the_repository_is_left_out_of_the_story_only_when_it_is_recognised(
    tmp_path: Path,
) -> None:
    said = "Kaiku start user story build in Turva we begin Kaiku stop user story "
    said += "Kaiku start user story build in clinic we begin Kaiku stop user story"

    stories = write(tmp_path, words("Ana", said))["stories"]

    assert [(story["repository"], story["lines"][0]["text"]) for story in stories] == [
        ("turva", "we begin"),
        (None, "in clinic we begin"),
    ]
