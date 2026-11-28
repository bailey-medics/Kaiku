"""Turn each request into a GitHub issue on Turva, labelled as a draft.

GitHub issues have no draft state, so the Kaiku label marks them until
triage: removing the label accepts an issue, closing it rejects it. Each
issue's number is saved in its request, so a second run never opens it
twice. A dry run writes the issues into the meeting folder instead.

A request that changes after its issue was opened, as at the final pass
after a live meeting, has its issue's title and body rewritten. A hash of
what was last published is kept in the request, so an unchanged request is
never edited.

The screenshot is the crop Claude chose, zoomed in on the element, or the
whole frame when there is no crop. A request said while no screen was
shared has no screenshot at all.
"""

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from kaiku.detect.check import request_path
from kaiku.frames import crop_path
from kaiku.meeting import Meeting
from kaiku.transcribe.timeline import meeting_start

LABEL = "Kaiku"
LONDON = ZoneInfo("Europe/London")

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


class PublishError(Exception):
    """An issue could not be opened. The message says which and why."""


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def gh_runner(token: str, gh: str = "gh") -> Runner:
    """A runner whose gh calls run `gh` with this token, or its own sign-in when it is empty.

    gh takes GH_TOKEN before anything else, so the token wins over any other
    token set on the machine. A wrapper script in front of gh can still
    replace it, so `gh` may name the real gh instead, and check_gh_token
    proves which token gh really uses.
    """

    def real(command: Sequence[str]) -> list[str]:
        if command and command[0] == "gh":
            return [gh, *command[1:]]

        return list(command)

    if not token:

        def run_signed_in(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
            return _run(real(command))

        return run_signed_in

    env = {**os.environ, "GH_TOKEN": token}

    def run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(real(command), capture_output=True, text=True, check=False, env=env)

    return run


def check_gh_token(run: Runner, token: str, gh: str) -> None:
    """Raise PublishError unless gh, run this way, really uses this token.

    `gh auth token` prints the token gh would send. A wrapper that swaps
    GH_TOKEN for a token of its own would open issues as somebody else, or
    be refused by GitHub with an error that never names the wrapper. With no
    token there is nothing to check: gh uses its own sign-in. The message
    never shows either token.
    """
    if not token:
        return

    try:
        shown = run(["gh", "auth", "token"])
    except OSError as error:
        raise PublishError(
            f"{gh} cannot be run ({error.strerror}). Set KAIKU_GH to the gh to use."
        ) from None

    if shown.returncode != 0 or shown.stdout.strip() != token:
        raise PublishError(
            f"{gh} does not use KAIKU_GITHUB_TOKEN: something in front of it, such as "
            "a wrapper script, replaces GH_TOKEN. Set KAIKU_GH to the real gh, "
            "such as /usr/bin/gh, and check with `kaiku gh-check`."
        )


def checked_gh_runner(token: str, gh: str) -> Runner:
    """A gh runner with this token, once check_gh_token has proved gh uses it."""
    run = gh_runner(token, gh)
    check_gh_token(run, token, gh)

    return run


def spoken_at(meeting: Meeting, at: float) -> datetime:
    """A meeting time as the UK clock time it was said."""
    return (meeting_start(meeting) + timedelta(seconds=at)).astimezone(LONDON)


def screenshot(meeting: Meeting, trigger: dict[str, Any], request: dict[str, Any]) -> Path | None:
    """The image an issue carries: the crop, else the whole frame, else none."""
    crop = crop_path(meeting, int(trigger["number"]))
    if request.get("crop") and crop.is_file():
        return crop

    if trigger.get("frame"):
        return meeting.folder / str(trigger["frame"])

    return None


def caption(meeting: Meeting, request: dict[str, Any], image: Path) -> str:
    if image == crop_path(meeting, int(request["number"])):
        return f"The shared screen when the request was made, zoomed in on {request['element']}"

    return "The shared screen when the request was made"


def render_body(meeting: Meeting, request: dict[str, Any], *, has_screenshot: bool = True) -> str:
    when = spoken_at(meeting, float(request["at"]))
    transcript = "\n".join(
        f"- **{line['speaker']}** ({float(line['at']):.0f}s): {line['text']}"
        for line in request["transcript"]
    )

    note = (
        "The screenshot below is the shared screen at the moment of the request.\n"
        if has_screenshot
        else ""
    )

    return f"""{request["summary"]}

- **Suspected file:** `{request["file"]}` ({request["component"]})
- **Page:** {request["page"]}
- **Element:** {request["element"]}
- **Raised by:** {request["raised_by"]}, {when:%d %B %Y} at {when:%H:%M:%S}

{request["reason"]}

<details>
<summary>What was said</summary>

{transcript}

</details>

{note}This issue was raised by Kaiku. It is a draft until triage: remove the
`{LABEL}` label to accept it, or close it to reject it.
"""


UPDATED_NOTE = "_Kaiku updated this issue after the meeting, from the whole transcript._"


def _save(path: Path, request: dict[str, Any]) -> None:
    path.write_text(json.dumps(request, indent=1), encoding="utf-8")


def content_hash(title: str, body: str) -> str:
    """A hash of an issue's title and body, to tell whether a request has changed."""
    return hashlib.sha256(f"{title}\n\n{body}".encode()).hexdigest()


def image_lines(body: str) -> list[str]:
    """The lines of an issue's body that show an attached picture."""
    return [line for line in body.splitlines() if line.lstrip().startswith("![") or "<img" in line]


def update_one(
    meeting: Meeting,
    trigger: dict[str, Any],
    repo: str,
    *,
    run: Runner = _run,
) -> str | None:
    """Rewrite a published request's issue if the request has changed since.

    Returns the issue's link when it was edited, or None when nothing changed.
    A request published before hashes were kept is left alone.
    """
    number = trigger["number"]
    path = request_path(meeting.folder, number)
    request = json.loads(path.read_text(encoding="utf-8"))
    title = request["title"]
    image = screenshot(meeting, trigger, request)
    body = render_body(meeting, request, has_screenshot=image is not None)
    latest = content_hash(title, body)

    if "published_hash" not in request or request["published_hash"] == latest:
        return None

    issue = str(request["issue"])
    viewed = run(["gh", "issue", "view", issue, "--repo", repo, "--json", "body", "-q", ".body"])
    if viewed.returncode != 0:
        raise PublishError(f"issue {issue}: gh issue view failed: {viewed.stderr.strip()}")

    pictures = "\n".join(image_lines(viewed.stdout))
    new_body = f"{body}\n{UPDATED_NOTE}\n"
    if pictures:
        new_body += f"\n{pictures}\n"

    edited = run(
        ["gh", "issue", "edit", issue, "--repo", repo, "--title", title, "--body", new_body]
    )
    if edited.returncode != 0:
        raise PublishError(f"issue {issue}: gh issue edit failed: {edited.stderr.strip()}")

    request["published_hash"] = latest
    _save(path, request)

    return str(request["issue_url"])


def publish_one(
    meeting: Meeting,
    trigger: dict[str, Any],
    repo: str,
    *,
    dry_run: bool,
    run: Runner = _run,
) -> str | None:
    """Open the issue for one request, or draft it if dry_run.

    Returns the issue's link or the draft's path, or None when the request
    already has an issue.
    """
    number = trigger["number"]
    path = request_path(meeting.folder, number)
    request = json.loads(path.read_text(encoding="utf-8"))
    title = request["title"]
    image = screenshot(meeting, trigger, request)
    body = render_body(meeting, request, has_screenshot=image is not None)

    if dry_run:
        draft = meeting.folder / "issues" / f"{number}.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        picture = f"\n![{caption(meeting, request, image)}]({image})\n" if image else ""
        draft.write_text(f"# {title}\n\n{body}{picture}", encoding="utf-8")
        return str(draft)

    if "issue" in request:
        return None

    created = run(
        [
            "gh",
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            title,
            "--body",
            body,
            "--label",
            LABEL,
        ]
    )
    found = re.search(r"/issues/(\d+)", created.stdout)
    if created.returncode != 0 or found is None:
        raise PublishError(f"request {number}: gh issue create failed: {created.stderr.strip()}")

    issue = int(found.group(1))
    request["issue"] = issue
    request["issue_url"] = created.stdout.strip().splitlines()[-1]
    request["published_hash"] = content_hash(title, body)
    _save(path, request)

    if image is None:
        return str(request["issue_url"])

    attached = run(
        [
            "gh",
            "issue",
            "edit",
            str(issue),
            "--repo",
            repo,
            "--attach",
            f"{image}#{caption(meeting, request, image)}",
        ]
    )
    if attached.returncode != 0:
        raise PublishError(
            f"issue {issue}: the screenshot did not attach: {attached.stderr.strip()}"
        )

    return str(request["issue_url"])


def publish(
    meeting: Meeting,
    repo: str,
    *,
    dry_run: bool,
    run: Runner = _run,
) -> list[str]:
    """Open an issue for each request not yet published, and update any that changed.

    A dry run drafts every request into the meeting folder instead.
    """
    triggers = json.loads((meeting.folder / "triggers.json").read_text(encoding="utf-8"))
    done: list[str] = []

    for trigger in triggers:
        if trigger.get("kind", "issue") != "issue":
            continue

        path = request_path(meeting.folder, trigger["number"])
        published = "issue" in json.loads(path.read_text(encoding="utf-8"))

        if published and not dry_run:
            result = update_one(meeting, trigger, repo, run=run)
        else:
            result = publish_one(meeting, trigger, repo, dry_run=dry_run, run=run)
        if result is not None:
            done.append(result)

    return done
