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
must be able to open issues on Turva. Put a token in `KAIKU_GITHUB_TOKEN`:
a fine-grained token owned by turva-uk, with Issues read and write on
Turva. Kaiku passes it to `gh`, so it wins over any other token on the
machine. Left empty, `gh` uses its own sign-in.

A wrapper script in front of `gh` can throw that token away and use one of
its own. Kaiku checks for this before it opens any issue, and stops if `gh`
is not using its token. Set `KAIKU_GH` to the real `gh`, such as
`/usr/bin/gh`, to get past such a wrapper. Run `uv run kaiku gh-check` to
see which token `gh` will use. It never prints the token.

## Record a meeting by hand

1. Record each person's audio as its own file, and the screen share as a
   video file, all starting together. VDO.Ninja's director view can do
   this. A meeting with no screen share leaves `screen` out, and its
   issues have no screenshot.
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
session to follow `procedure.md`. Claude picks a crop around what each
request is about, and the issue shows that crop. With `--dry-run` the
issues are written into the folder's `issues/`. Without it, they are
opened on Turva.

`uv run kaiku clean` deletes meeting folders older than
`KAIKU_KEEP_DAYS`. In one with written user stories, it keeps
`stories/` and `meeting.json` and deletes everything else.

## Join the call

`uv run kaiku join` joins the room in `KAIKU_ROOM_LINK` in headless
Chrome, records each person and screen share into a new folder under
`recordings/`, and processes the meeting once everyone has left.
`--dry-run` drafts the issues rather than opening them. `just
timer-install` makes it join at 13:58 UK time every Friday, and `just
timer-remove` stops that.

## Live mode

In live mode Kaiku listens while the call is recorded, and opens each
issue a minute or so after the "Kaiku issue". It turns on with
`KAIKU_MODE=live` in `.env`, or for one run with `kaiku join --live`.
`--after` keeps one run after the call. The default is `after`.

The recordings are transcribed in chunks as they grow, each with some
audio either side of it, so a "Kaiku issue" across two chunks is still
heard. A request is ready once its speaker has been quiet for a while,
or a set time after the trigger. Claude then writes it, following "One
request, during the meeting" in `procedure.md`, and its issue is
opened. The settings, in seconds:

- **`KAIKU_LIVE_CHUNK_SECONDS`** - the new audio in each chunk, 30.
- **`KAIKU_LIVE_OVERLAP_SECONDS`** - the extra audio either side, 10.
- **`KAIKU_LIVE_QUIET_SECONDS`** - how long the speaker is quiet before
  the request is drafted, 15.
- **`KAIKU_LIVE_WAIT_SECONDS`** - the longest wait after the trigger, 90.

`KAIKU_LIVE_WHISPER_MODEL`, `base.en` by default, is smaller than the
after-the-call model so it keeps up. `uv run kaiku speed <meeting
folder>` times it on a recorded meeting.

The final pass always runs once everyone has left. The whole meeting is
transcribed again, each request is matched to its live one, and Claude
rewrites them all from the whole transcript. A live issue whose request
changed is updated, and any request the call missed is opened.

## Business meetings

A business meeting uses the same room. Ask Claude in the `kaiku`
session to start one, and it runs `just business`, which records in
the background. The meeting ends when everyone has left, or with `just
business-stop`.

As well as "Kaiku issue", a business meeting listens for:

- **"Kaiku action"** - such as "Kaiku action for Ana, send the contract
  by Tuesday". Kaiku adds it to the sheet, owned by Ana.
- **"Kaiku done"** - such as "Kaiku done, the contract went yesterday".
  Kaiku ticks the action off, with the words that show it is done.

After the call, Claude also reads the open actions against the whole
meeting, and ticks off any it clearly reports done, following
`procedure-business.md`. Anything unclear is noted on the row and left
open. In live mode, actions and ticks are written during the call too.

The actions live in a private Google Sheet, with one row per action and
these columns: ID, Action, Owner, Due, Status, Raised on, Raised by,
Done on, Evidence, Meeting and Screenshot. Status is Open, Done or
Dropped, and can be changed by hand between meetings.

To set it up:

1. In Google Cloud, make a project, turn on the Google Sheets and Google
   Drive APIs, and make a service account with a JSON key. Save the key
   as `~/.config/kaiku/google-key.json`, outside the repository.
2. Make the sheet, and share it with the service account's email as an
   editor. Put its ID, the part of its link between `/d/` and `/edit`,
   in `.env` as `KAIKU_SHEET_ID`.
3. For screenshots, make a folder on a shared drive, add the service
   account to the shared drive, and put the folder's ID in `.env` as
   `KAIKU_DRIVE_FOLDER_ID`. Without it, actions have no screenshot.
4. Write `~/.config/kaiku/people.json`, mapping each person's name in
   the call to their name in the sheet, such as `{"ana_laptop": "Ana"}`.
5. Run `uv run kaiku sheet-check`. It sets up an empty sheet's header
   and Status dropdown, or says what is wrong with one already set up.

`kaiku join --purpose business --dry-run` writes the sheet's changes
into the meeting folder's `sheet-changes.md` instead.

## Develop

`just test` runs the tests, and `just lint` runs ruff and mypy.

Run `just hooks` once after cloning. It points git at `.githooks/`, so
every commit runs the checks in `.pre-commit-config.yaml` on the staged
files: ruff, mypy, spelling, secret scanning, the workflow and shell
checks, and a check for home and dev set-up details. `just pc` runs them
all over every file. The hook needs `pre-commit`
(`uv tool install pre-commit`).

The home details check also refuses the words in
`~/.config/kaiku/home-details-denylist`, one per line, such as your own
devices' hostnames. It makes the file the first time it runs, and the
file stays outside the repository.

CI, in `.github/workflows/ci.yml`, runs every pre-commit check and both
test suites on each push to `main`.
