"""Tests for kaiku.builds."""

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from kaiku.builds import (
    BUILDS_FILE,
    NOT_ALLOWED,
    NOT_APPROVED,
    NOT_RECOGNISED,
    BuildError,
    BuildRecord,
    read_builds,
    read_record,
    record_builds,
    write_builds,
)

APPROVED = {"turva": Path("/made/up/turva"), "app": Path("/made/up/app")}

RECORD = BuildRecord(
    id="abc-123",
    date="2026-12-04T15:00:00+00:00",
    repository="turva",
    checkout="/made/up/turva",
    worktree="/made/up/turva-2",
    reservation="0123456789abcdef",
    meeting="/made/up/recordings/2026-12-04-1400",
    story="/made/up/recordings/2026-12-04-1400/stories/1.md",
)


def told(folder: Path, *stories: dict[str, Any]) -> None:
    """Write stories.json with these, each by Ana and for Turva unless it says otherwise."""
    entries = [
        {"number": number, "started_by": "Ana", "repository": "turva", "at": number * 60.0, **story}
        for number, story in enumerate(stories, start=1)
    ]
    (folder / "stories.json").write_text(json.dumps({"stories": entries}), encoding="utf-8")


def test_each_story_has_one_build_under_its_own_number(tmp_path: Path) -> None:
    told(tmp_path, {}, {"number": 4, "repository": "app"})

    builds = record_builds(tmp_path, ("Ana",), APPROVED)

    assert [(b.story, b.at, b.started_by, b.repository, b.state, b.reason) for b in builds] == [
        (1, 60.0, "Ana", "turva", "accepted", ""),
        (4, 120.0, "Ana", "app", "accepted", ""),
    ]
    assert read_builds(tmp_path) == builds
    assert not (tmp_path / "builds.new").exists()


@pytest.mark.parametrize(
    ("story", "reason"),
    [
        ({"repository": None}, NOT_RECOGNISED),
        ({"repository": "gone"}, NOT_APPROVED),
        ({"started_by": "Bo"}, NOT_ALLOWED),
    ],
)
def test_a_story_that_may_not_be_built_says_why(
    tmp_path: Path, story: dict[str, Any], reason: str
) -> None:
    told(tmp_path, story)

    (build,) = record_builds(tmp_path, ("Ana",), APPROVED)

    assert (build.state, build.reason) == ("refused", reason)


def test_a_story_from_before_repositories_is_refused(tmp_path: Path) -> None:
    entry = {"number": 1, "started_by": "Ana", "at": 60.0}
    (tmp_path / "stories.json").write_text(json.dumps({"stories": [entry]}), encoding="utf-8")

    assert record_builds(tmp_path, ("Ana",), APPROVED)[0].state == "refused"


def test_a_second_run_keeps_what_is_recorded_and_adds_what_is_new(tmp_path: Path) -> None:
    told(tmp_path, {}, {"repository": None})
    first = record_builds(tmp_path, ("Ana",), APPROVED)
    told(tmp_path, {"repository": "app", "at": 61.0}, {}, {})

    second = record_builds(tmp_path, (), APPROVED)

    assert second[:2] == first
    assert (second[2].story, second[2].reason) == (3, NOT_ALLOWED)


def test_a_build_is_kept_when_its_story_is_not_found_again(tmp_path: Path) -> None:
    told(tmp_path, {}, {})
    record_builds(tmp_path, ("Ana",), APPROVED)
    told(tmp_path, {})

    assert [b.story for b in record_builds(tmp_path, ("Ana",), APPROVED)] == [1, 2]


@pytest.mark.parametrize(
    "text",
    ["", "[]", "{}", '{"builds": [{}]}', '{"builds": [1]}', '{"builds": 1}'],
)
def test_builds_that_cannot_be_read_are_an_error_and_never_replaced(
    tmp_path: Path, text: str
) -> None:
    told(tmp_path, {})
    (tmp_path / BUILDS_FILE).write_text(text, encoding="utf-8")

    with pytest.raises(BuildError, match="could not be read"):
        record_builds(tmp_path, ("Ana",), APPROVED)
    assert (tmp_path / BUILDS_FILE).read_text(encoding="utf-8") == text


def test_a_state_that_is_not_known_is_an_error(tmp_path: Path) -> None:
    told(tmp_path, {})
    (build,) = record_builds(tmp_path, ("Ana",), APPROVED)
    write_builds(tmp_path, [replace(build, state="other")])  # type: ignore[arg-type]

    with pytest.raises(BuildError, match="could not be read"):
        read_builds(tmp_path)


def write_record(root: Path, content: dict[str, Any], folder: str = "abc-123") -> None:
    (root / folder).mkdir(parents=True, exist_ok=True)
    (root / folder / "build.json").write_text(json.dumps(content), encoding="utf-8")


def test_a_good_record_is_read(tmp_path: Path) -> None:
    write_record(tmp_path, asdict(RECORD))

    assert read_record("abc-123", tmp_path) == RECORD


@pytest.mark.parametrize("id", ["", "..", "../abc-123", "a b", "-a", "abc-123\n", "a" * 33])
def test_an_id_that_is_not_allowed_is_never_looked_for(tmp_path: Path, id: str) -> None:
    write_record(tmp_path, asdict(RECORD))

    with pytest.raises(BuildError, match="not a build id"):
        read_record(id, tmp_path)


def test_a_record_that_is_missing_incomplete_or_anothers_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="could not be read"):
        read_record("abc-123", tmp_path)

    whole = asdict(RECORD)
    for changed in ({"id": "def-456"}, {"worktree": 1}, {"meeting": None}):
        write_record(tmp_path, {**whole, **changed})
        with pytest.raises(BuildError, match="not a good one"):
            read_record("abc-123", tmp_path)

    del whole["worktree"]
    write_record(tmp_path, whole)
    with pytest.raises(BuildError, match="could not be read"):
        read_record("abc-123", tmp_path)
