"""Tests for kaiku.handover, with a stand-in tmux and a fake clock."""

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from kaiku.handover import RUN_TIMEOUT, STALE_FLAG, WAIT_FOR_IDLE, Handover, HandoverError


@dataclass
class FakeSession:
    """tmux and the busy hook together: a prompt sets the flag, and the turn ends later."""

    flag: Path
    clock: list[float]
    running: bool = True
    turn_length: float | None = 30.0
    typed: list[str] = field(default_factory=list)
    calls: list[tuple[str, ...]] = field(default_factory=list)
    turn_ends: float | None = None

    def tmux(self, *args: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[0] == "has-session":
            return subprocess.CompletedProcess(args, 0 if self.running else 1, "", "")
        if args[0] == "new-session":
            self.running = True
        if args[0] == "send-keys" and args[3] == "-l":
            self.typed.append(args[4])
            if not args[4].startswith("/") and self.turn_length is not None:
                self.flag.parent.mkdir(parents=True, exist_ok=True)
                self.flag.write_text(str(int(self.clock[0])))
                self.turn_ends = self.clock[0] + self.turn_length

        return subprocess.CompletedProcess(args, 0, "", "")

    def sleep(self, seconds: float) -> None:
        self.clock[0] += seconds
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
