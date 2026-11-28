"""Turn each request into a GitHub issue on Turva, labelled as a draft.

GitHub issues have no draft state, so the Kaiku label marks them until
triage: removing the label accepts an issue, closing it rejects it. Each
issue's number is saved in its request, so a second run never opens it
twice. A dry run writes the issues into the meeting folder instead.
"""

import json
import re
import subprocess
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from kaiku.detect.check import request_path
from kaiku.meeting import Meeting
from kaiku.transcribe.timeline import meeting_start

LABEL = "Kaiku"
LONDON = ZoneInfo("Europe/London")

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


class PublishError(Exception):
    """An issue could not be opened. The message says which and why."""


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def spoken_at(meeting: Meeting, at: float) -> datetime:
    """A meeting time as the UK clock time it was said."""
    return (meeting_start(meeting) + timedelta(seconds=at)).astimezone(LONDON)


def render_body(meeting: Meeting, request: dict[str, Any]) -> str:
    when = spoken_at(meeting, float(request["at"]))
    transcript = "\n".join(
        f"- **{line['speaker']}** ({float(line['at']):.0f}s): {line['text']}"
        for line in request["transcript"]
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

The screenshot below is the shared screen at the moment of the request.
This issue was raised by Kaiku. It is a draft until triage: remove the
`{LABEL}` label to accept it, or close it to reject it.
"""


def _save(path: Path, request: dict[str, Any]) -> None:
    path.write_text(json.dumps(request, indent=1), encoding="utf-8")


def publish(
    meeting: Meeting,
    repo: str,
    *,
    dry_run: bool,
    run: Runner = _run,
) -> list[str]:
    """Open an issue for each request not yet published, or draft them if dry_run."""
    triggers = json.loads((meeting.folder / "triggers.json").read_text(encoding="utf-8"))
    done: list[str] = []

    for trigger in triggers:
        number = trigger["number"]
        path = request_path(meeting.folder, number)
        request = json.loads(path.read_text(encoding="utf-8"))
        title = request["title"]
        body = render_body(meeting, request)
        frame = meeting.folder / trigger["frame"]

        if dry_run:
            draft = meeting.folder / "issues" / f"{number}.md"
            draft.parent.mkdir(parents=True, exist_ok=True)
            draft.write_text(f"# {title}\n\n{body}\n![Screenshot]({frame})\n", encoding="utf-8")
            done.append(str(draft))
            continue

        if "issue" in request:
            continue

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
            raise PublishError(
                f"request {number}: gh issue create failed: {created.stderr.strip()}"
            )

        issue = int(found.group(1))
        request["issue"] = issue
        request["issue_url"] = created.stdout.strip().splitlines()[-1]
        _save(path, request)

        attached = run(
            [
                "gh",
                "issue",
                "edit",
                str(issue),
                "--repo",
                repo,
                "--attach",
                f"{frame}#The shared screen when the request was made",
            ]
        )
        if attached.returncode != 0:
            raise PublishError(
                f"issue {issue}: the screenshot did not attach: {attached.stderr.strip()}"
            )

        done.append(request["issue_url"])

    return done
