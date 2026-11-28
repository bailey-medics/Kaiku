"""Tests for kaiku.handover, with a stand-in tmux and a fake clock."""

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from kaiku.handover import (
    CLEAR_TIMEOUT,
    FIRST_TRY,
    RUN_TIMEOUT,
    STALE_FLAG,
    WAIT_FOR_IDLE,
    Handover,
    HandoverError,
)


@dataclass
class FakeSession:
    """tmux and the hooks together.

    Typed text sits in the input box until Enter submits it. A submitted
    /clear writes the ready file clear_takes seconds later, and keys typed
    before then are lost. A submitted prompt sets the busy flag, and the turn
    ends turn_length seconds later. With lose_prompt_enter, the first Enter
    after the prompt does nothing, as when the key arrives before the box can
    take it, and the prompt stays in the box.
    """

    flag: Path
    clock: list[float]
    running: bool = True
    turn_length: float | None = 30.0
    clear_takes: float | None = 2.0
    lose_prompt_enter: bool = False
    typed: list[str] = field(default_factory=list)
    typed_at: list[float] = field(default_factory=list)
    calls: list[tuple[str, ...]] = field(default_factory=list)
    turn_ends: float | None = None
    ready_at: float | None = None
    clearing: bool = False
    box: str = ""

    @property
    def ready(self) -> Path:
        return self.flag.with_name("ready")

    def tmux(self, *args: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[0] == "has-session":
            return subprocess.CompletedProcess(args, 0 if self.running else 1, "", "")
        if args[0] == "new-session":
            self.running = True
        if args[0] == "send-keys" and args[3] == "-l":
            self.typed.append(args[4])
            self.typed_at.append(self.clock[0])
            if not self.clearing:
                self.box += args[4]
        if args[0] == "send-keys" and args[3] == "Enter":
            self.enter()

        return subprocess.CompletedProcess(args, 0, "", "")

    def enter(self) -> None:
        if self.clearing:
            return
        if self.lose_prompt_enter and self.box and self.box != "/clear":
            self.lose_prompt_enter = False
            return

        submitted, self.box = self.box, ""
        if submitted == "/clear":
            self.clearing = True
            if self.clear_takes is not None:
                self.ready_at = self.clock[0] + self.clear_takes
            else:
                self.clearing = False
        elif submitted and self.turn_length is not None:
            self.flag.parent.mkdir(parents=True, exist_ok=True)
            self.flag.write_text(str(int(self.clock[0])))
            self.turn_ends = self.clock[0] + self.turn_length

    def sleep(self, seconds: float) -> None:
        self.clock[0] += seconds
        if self.ready_at is not None and self.clock[0] >= self.ready_at:
            self.ready.parent.mkdir(parents=True, exist_ok=True)
            self.ready.write_text(str(int(self.ready_at)))
            self.ready_at = None
            self.clearing = False
        if self.turn_ends is not None and self.clock[0] >= self.turn_ends:
            self.flag.unlink(missing_ok=True)
            self.turn_ends = None


def handover(session: FakeSession) -> Handover:
    return Handover(
        flag=session.flag,
        tmux=session.tmux,
        clock=lambda: session.clock[0],
        sleep=session.sleep,
    )


def make(tmp_path: Path, **kwargs: object) -> FakeSession:
    return FakeSession(flag=tmp_path / "busy", clock=[1_000_000.0], **kwargs)  # type: ignore[arg-type]


def test_clear_comes_before_the_prompt_and_the_turn_is_waited_for(tmp_path: Path) -> None:
    session = make(tmp_path)

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed[0] == "/clear"
    assert "procedure.md" in session.typed[1]
    assert "/turva" in session.typed[1]
    assert not session.flag.exists()


def test_nothing_is_typed_while_a_person_is_busy(tmp_path: Path) -> None:
    session = make(tmp_path)
    session.flag.write_text(str(int(session.clock[0])))
    session.turn_ends = session.clock[0] + 600

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    first_typed = next(i for i, c in enumerate(session.calls) if c[0] == "send-keys")
    assert session.clock[0] >= 1_000_600
    assert first_typed > 0
    assert session.typed[0] == "/clear"


def test_a_session_busy_too_long_is_given_up_on_and_nothing_is_typed(tmp_path: Path) -> None:
    session = make(tmp_path)
    session.flag.write_text(str(int(session.clock[0])))
    session.turn_ends = session.clock[0] + WAIT_FOR_IDLE + 600

    with pytest.raises(HandoverError, match="busy for an hour"):
        handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed == []


def test_a_stale_flag_is_ignored(tmp_path: Path) -> None:
    session = make(tmp_path)
    session.flag.write_text(str(int(session.clock[0] - STALE_FLAG - 60)))

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed[0] == "/clear"


def test_a_prompt_that_never_starts_a_turn_is_reported(tmp_path: Path) -> None:
    session = make(tmp_path, turn_length=None)

    with pytest.raises(HandoverError, match="did not reach Claude"):
        handover(session).hand_over(tmp_path / "meeting", Path("/turva"))


def test_a_turn_that_never_ends_is_reported(tmp_path: Path) -> None:
    session = make(tmp_path, turn_length=RUN_TIMEOUT + 600)

    with pytest.raises(HandoverError, match="did not finish"):
        handover(session).hand_over(tmp_path / "meeting", Path("/turva"))


def test_a_missing_session_is_started_with_claude_in_it(tmp_path: Path) -> None:
    session = make(tmp_path, running=False)

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    new = next(c for c in session.calls if c[0] == "new-session")
    assert new[new.index("-s") + 1] == "kaiku"
    assert "claude --continue --remote-control kaiku" in new[-1]


def test_the_prompt_waits_for_a_slow_clear_to_finish(tmp_path: Path) -> None:
    session = make(tmp_path, clear_takes=12.0)

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed_at[1] >= session.typed_at[0] + 12
    assert "procedure.md" in session.typed[1]
    assert not session.flag.exists()


def test_a_stale_ready_file_from_an_earlier_clear_is_not_trusted(tmp_path: Path) -> None:
    session = make(tmp_path, clear_takes=12.0)
    session.ready.write_text(str(int(session.clock[0] - 600)))

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed_at[1] >= session.typed_at[0] + 12


def test_a_session_without_the_ready_hook_is_typed_into_after_a_limit(tmp_path: Path) -> None:
    session = make(tmp_path, clear_takes=None)

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    assert session.typed_at[1] >= session.typed_at[0] + CLEAR_TIMEOUT
    assert not session.ready.exists()
    assert not session.flag.exists()


def test_a_lost_enter_is_pressed_again_and_the_prompt_is_not_retyped(tmp_path: Path) -> None:
    session = make(tmp_path, lose_prompt_enter=True)

    handover(session).hand_over(tmp_path / "meeting", Path("/turva"))

    enters = [c for c in session.calls if c[0] == "send-keys" and c[-1] == "Enter"]
    assert len(session.typed) == 2
    assert len(enters) == 3
    assert session.clock[0] >= session.typed_at[1] + FIRST_TRY
    assert not session.flag.exists()
