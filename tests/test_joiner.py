"""Tests for the joiner's parts that need no browser."""

import base64
import json
from datetime import date
from pathlib import Path

from kaiku.joiner.browser import EVERYONE_LEFT, NO_SHOW, until_stopped
from kaiku.joiner.store import MeetingStore, file_name
from kaiku.meeting import load_meeting


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_chunks_append_to_each_streams_own_file(tmp_path: Path) -> None:
    store = MeetingStore(folder=tmp_path, day=date(2026, 12, 4))
    store.start("abc", "Ana", "2026-12-04T14:00:03.000Z")
    store.start("abc:s", "", "2026-12-04T14:00:05.000Z")

    store.chunk("abc", b64(b"one"))
    store.chunk("abc:s", b64(b"screen"))
    store.chunk("abc", b64(b"two"))

    assert (tmp_path / "abc.webm").read_bytes() == b"onetwo"
    assert (tmp_path / "abc_s.webm").read_bytes() == b"screen"


def test_meeting_json_gets_each_start_time_and_loads(tmp_path: Path) -> None:
    store = MeetingStore(folder=tmp_path, day=date(2026, 12, 4))
    store.start("abc", "Ana", "2026-12-04T14:00:03.000Z")
    store.start("xyz", "", "2026-12-04T14:00:04.000Z")
    store.start("abc:s", "", "2026-12-04T14:00:05.000Z")
    for stream in ("abc", "xyz", "abc:s"):
        store.chunk(stream, b64(b"data"))

    data = json.loads((tmp_path / "meeting.json").read_text(encoding="utf-8"))
    meeting = load_meeting(tmp_path)

    assert data["participants"][0] == {
        "name": "Ana",
        "audio": "abc.webm",
        "started_at": "2026-12-04T14:00:03.000Z",
    }
    assert data["participants"][1]["name"] == "xyz"
    assert data["screen"] == {"video": "abc_s.webm", "started_at": "2026-12-04T14:00:05.000Z"}
    assert [p.name for p in meeting.participants] == ["Ana", "xyz"]


def test_a_stream_id_becomes_a_safe_file_name() -> None:
    assert file_name("5Aq:s") == "5Aq_s.webm"
    assert file_name("../x") == "_x.webm"


def test_it_stops_at_the_stop_file_or_the_limit(tmp_path: Path) -> None:
    finished = until_stopped(tmp_path / "STOP", limit=100.0)

    assert not finished(2, 2, 50.0)
    assert finished(2, 2, 100.0)
    (tmp_path / "STOP").touch()
    assert finished(2, 2, 1.0)


def test_it_leaves_only_if_nobody_ever_came(tmp_path: Path) -> None:
    finished = until_stopped(tmp_path / "STOP", limit=10 * 3600.0)

    assert not finished(0, 0, NO_SHOW - 1)
    assert finished(0, 0, NO_SHOW)

    came = until_stopped(tmp_path / "STOP", limit=10 * 3600.0)
    assert not came(2, 3, NO_SHOW)
    assert not came(0, 3, NO_SHOW + 60)


def test_it_finishes_once_everyone_has_left(tmp_path: Path) -> None:
    finished = until_stopped(tmp_path / "STOP", limit=10 * 3600.0)

    assert not finished(2, 2, 60.0)
    assert not finished(0, 2, 61.0)
    assert not finished(0, 2, 60.0 + EVERYONE_LEFT - 1)
    assert finished(0, 2, 60.0 + EVERYONE_LEFT)


def test_it_does_not_finish_while_a_stream_is_live(tmp_path: Path) -> None:
    finished = until_stopped(tmp_path / "STOP", limit=10 * 3600.0)

    assert not finished(1, 3, 5000.0)
    assert not finished(1, 3, 9000.0)


def test_a_dropped_connection_that_comes_back_does_not_end_the_meeting(tmp_path: Path) -> None:
    finished = until_stopped(tmp_path / "STOP", limit=10 * 3600.0)

    assert not finished(1, 1, 100.0)
    assert not finished(0, 1, 130.0)
    assert not finished(1, 1, 150.0)
    assert not finished(0, 1, 150.0 + EVERYONE_LEFT - 1)


def test_the_timer_joins_on_fridays_at_13_58_london_time() -> None:
    timer = Path(__file__).resolve().parent.parent / "systemd" / "kaiku-join.timer"

    assert "OnCalendar=Fri *-*-* 13:58:00 Europe/London" in timer.read_text(encoding="utf-8")


def test_a_business_meeting_writes_its_purpose_and_loads_as_one(tmp_path: Path) -> None:
    store = MeetingStore(folder=tmp_path, day=date(2026, 12, 4), purpose="business")
    store.start("abc", "Ana", "2026-12-04T14:00:03.000Z")
    store.chunk("abc", b64(b"data"))

    data = json.loads((tmp_path / "meeting.json").read_text(encoding="utf-8"))

    assert data["purpose"] == "business"
    assert load_meeting(tmp_path).purpose == "business"
