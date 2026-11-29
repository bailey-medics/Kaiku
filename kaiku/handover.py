"""Hand a meeting to Claude Code in the `kaiku` tmux session, as Digest does.

Wait until the session is idle, type /clear and then a prompt to follow
procedure.md, and wait for the turn to start and finish. The busy flag is
kept by .claude/hooks/busy.sh: it holds the time a turn began, and is
removed when the turn ends. The same hook writes a ready file when a /clear
finishes, and the prompt is typed only after that, since keys typed while
the clear is still running are lost.

A prompt that has not started a turn after a while has Enter pressed again,
which submits it if it is sitting in the input box. It is never typed a
second time: if the first copy was only slow, a second would run the
meeting twice and open every issue twice.

/clear wipes the conversation in the session, which is also where Kaiku is
developed, so a session a person is using is waited for, and given up on
after a limit rather than interrupted.
"""

import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

SESSION = "kaiku"
CHECKOUT = Path(__file__).resolve().parent.parent

WAIT_FOR_IDLE = 60 * 60  # a person in the session: wait this long, then give up
STALE_FLAG = 6 * 60 * 60  # a flag older than this is left over from a crash
CLEAR_TIMEOUT = 30  # wait this long for /clear to finish, then type anyway
SETTLE = 2  # after the clear, give the input box this long to draw
FIRST_TRY = 30  # a prompt that has not started a turn by now has Enter pressed again
START_TIMEOUT = 120  # the prompt must reach Claude within this
RUN_TIMEOUT = 2 * 60 * 60  # Claude must finish the meeting within this
POLL = 5


class HandoverError(Exception):
    """The meeting could not be handed to Claude. The message says why."""


def default_flag() -> Path:
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))

    return state / "kaiku" / "busy"


def _tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], capture_output=True, text=True, check=False)


def prompt_for(folder: Path, turva: Path) -> str:
    return (
        f"Follow procedure.md for the meeting folder {folder.resolve()}, "
        f"with the Turva checkout at {turva}."
    )


def prompt_for_final(folder: Path, turva: Path) -> str:
    return (
        'Follow the "Final pass after a live meeting" section of procedure.md '
        f"for the meeting folder {folder.resolve()}, with the Turva checkout at {turva}."
    )


def prompt_for_business(folder: Path) -> str:
    return f"Follow procedure-business.md for the meeting folder {folder.resolve()}."


def prompt_for_stories(folder: Path) -> str:
    return f"Follow procedure-story.md for the meeting folder {folder.resolve()}."


def prompt_for_live_story(folder: Path, number: int) -> str:
    return (
        'Follow the "One story, during the meeting" section of procedure-story.md '
        f"for user story {number} in the meeting folder {folder.resolve()}."
    )


def prompt_for_live_business(folder: Path, number: int) -> str:
    return (
        'Follow the "One action, during the meeting" section of procedure-business.md '
        f"for trigger {number} in the meeting folder {folder.resolve()}."
    )


def prompt_for_request(folder: Path, turva: Path, number: int) -> str:
    return (
        'Follow the "One request, during the meeting" section of procedure.md '
        f"for request {number} in the meeting folder {folder.resolve()}, "
        f"with the Turva checkout at {turva}."
    )


@dataclass
class Handover:
    flag: Path = field(default_factory=default_flag)
    tmux: Callable[..., subprocess.CompletedProcess[str]] = _tmux
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep
    session: str = SESSION

    def _flag_time(self) -> int | None:
        try:
            return int(self.flag.read_text().strip())
        except (FileNotFoundError, ValueError):
            return None

    def busy(self) -> bool:
        began = self._flag_time()
        if began is None:
            return False

        if self.clock() - began > STALE_FLAG:
            self.flag.unlink(missing_ok=True)
            return False

        return True

    def _ready_time(self) -> int | None:
        try:
            return int(self.flag.with_name("ready").read_text().strip())
        except (FileNotFoundError, ValueError):
            return None

    def _waited(self, done: Callable[[], bool], limit: float) -> bool:
        """Poll until done, and say whether it was done within the limit."""
        started = self.clock()

        while not done():
            if self.clock() - started > limit:
                return False
            self.sleep(POLL)

        return True

    def _wait(self, done: Callable[[], bool], limit: float, what: str) -> None:
        if not self._waited(done, limit):
            raise HandoverError(what)

    def ensure_session(self) -> None:
        """Start the session with Claude in it, as the boot script does, if it is not running."""
        if self.tmux("has-session", "-t", f"={self.session}").returncode == 0:
            return

        command = (
            f"bash -lc 'claude --continue --remote-control {self.session} "
            f"|| claude --remote-control {self.session}; exec bash'"
        )
        started = self.tmux("new-session", "-d", "-s", self.session, "-c", str(CHECKOUT), command)
        if started.returncode != 0:
            raise HandoverError(f"could not start the {self.session} session: {started.stderr}")

        self.sleep(15)

    def send(self, text: str) -> None:
        target = f"={self.session}:"
        self.tmux("send-keys", "-t", target, "-l", text)
        self.press_enter()

    def press_enter(self) -> None:
        self.tmux("send-keys", "-t", f"={self.session}:", "Enter")

    def clear(self) -> None:
        """Type /clear and wait for the session to take input again.

        A session without the ready hook, such as one started before it was
        added, never writes the file, so after a limit the prompt is typed
        anyway, and the check that the turn started still catches a lost one.
        """
        cleared_at = int(self.clock())
        self.send("/clear")

        def ready() -> bool:
            finished = self._ready_time()
            return finished is not None and finished >= cleared_at - 1

        self._waited(ready, CLEAR_TIMEOUT)
        self.sleep(SETTLE)

    def hand_over(self, folder: Path, turva: Path, prompt: str | None = None) -> None:
        """Have Claude follow procedure.md for the meeting, and wait until it has.

        prompt replaces the whole-meeting prompt, as for one live request.
        """
        self.ensure_session()

        self._wait(
            lambda: not self.busy(),
            WAIT_FOR_IDLE,
            f"the {self.session} session was busy for an hour, so the meeting was not "
            "processed. Run kaiku process again when it is free.",
        )

        self.clear()
        sent_at = self.clock()
        self.send(prompt if prompt is not None else prompt_for(folder, turva))

        def started() -> bool:
            began = self._flag_time()
            return began is not None and began >= int(sent_at) - 1

        if not self._waited(started, FIRST_TRY):
            self.press_enter()
            self._wait(started, START_TIMEOUT, "the prompt did not reach Claude.")

        self._wait(
            lambda: self._flag_time() is None,
            RUN_TIMEOUT,
            "Claude did not finish the meeting within two hours.",
        )
