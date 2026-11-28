# Kaiku

Kaiku (Finnish for echo) records Turva's Friday paired programming
sessions on VDO.Ninja and turns spoken requests into GitHub issues.
Anyone in the call says "Kaiku issue", then what they want changed.
After the call, Kaiku finds each request, takes a screenshot of the
shared screen at that moment, works out which part of Turva it is
about, and opens an issue on Turva labelled `Kaiku`, as a draft for
the team to triage.

The repository is public. Nothing from a meeting is ever committed:
recordings, transcripts and frames stay in the git-ignored
`recordings/` folder on the dev box.

## Set up

```bash
uv sync
cp .env.example .env
```

Fill in `.env`. `KAIKU_ROOM_LINK` is only needed for the bot that joins
the call. ffmpeg must be installed (`sudo apt install ffmpeg`), and `gh`
must be signed in with permission to open issues on Turva.

## Record a meeting by hand

1. Record each person's audio as its own file, and the screen share as a
   video file, all starting together. VDO.Ninja's director view can do
   this, or the bot once it is built.
2. Put the files in a folder under `recordings/`, such as
   `recordings/2026-12-04/`.
3. Write `meeting.json` beside them, with each file's start time in UTC:

   ```json
   {
     "date": "2026-12-04",
     "participants": [
       {"name": "Ana", "audio": "ana.webm", "started_at": "2026-12-04T14:00:03.120Z"}
     ],
     "screen": {"video": "screen.webm", "started_at": "2026-12-04T14:00:05.900Z"}
   }
   ```

## Process it

```bash
uv run kaiku process recordings/2026-12-04 --dry-run
```

This transcribes each person, finds each "Kaiku issue", takes the
frames, and hands the meeting to Claude Code in the `kaiku` tmux
session to follow `procedure.md`. With `--dry-run` the issues are
written into the folder's `issues/`. Without it, they are opened on
Turva.

`uv run kaiku clean` deletes meeting folders older than
`KAIKU_KEEP_DAYS`.

## Develop

`just test` runs the tests, and `just lint` runs ruff and mypy.
