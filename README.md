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

To find the file a request is about, Claude reads Turva with `uv run
kaiku turva fetch`, `list`, `search` and `show`. They read only its
`main`, in the checkout in `KAIKU_TURVA_PATH`, and take no git options.

`uv run kaiku clean` deletes meeting folders older than
`KAIKU_KEEP_DAYS`. In one with written user stories, it keeps
`stories/` and `meeting.json` and deletes everything else. It also deletes
each build's record in `~/.local/state/kaiku/builds/` after the same
number of days, unless its worktree is still reserved.

## Join the call

### The room's links

Give every guest the same link. It asks for the room's password and
their name, and shows names on the videos:

```text
https://vdo.ninja/?room=<room>&label&password&showlabels
```

- **Don't put the password or anyone's name in the guest link.** Send the
  password separately. Make it long, using only letters and numbers, up to
  49 characters. Capitals matter.
- **Share this link, not one copied after joining**, which may have
  somebody's name in it.
- **Everyone needs a different name**, in plain English letters. Anyone in
  `KAIKU_BUILDERS` must type theirs exactly as it is there. A password
  does not prove who somebody is.

Kaiku can't type a password, so put it in `KAIKU_ROOM_LINK`, in `.env`:

```text
https://vdo.ninja/?scene=0&room=<room>&password=<password>
```

Never commit the real room name or password. After changing the links, do
a dry run and check the names in its `meeting.json`.

### Start Kaiku

`uv run kaiku join` joins the room in `KAIKU_ROOM_LINK` in headless
Chrome, records each person and screen share into a new folder under
`recordings/`, and processes the meeting once everyone has left.
`--dry-run` drafts the issues rather than opening them. `just
timer-install` makes it join at 13:58 UK time every Friday, and `just
timer-remove` stops that.

To start a dev call from Claude in the `kaiku` session, type one of these:

- **"start dev mode"** - runs `just dev`, and opens issues after the call.
- **"start dev mode live"** - runs `just dev --live`, and opens them
  during it.
- **"start dev mode as a dry run"** - runs `just dev --dry-run`, and only
  drafts them.
- **"stop dev mode"** - runs `just dev-stop`, which ends the recording as
  if everyone had left. If nobody has joined, Kaiku just stops waiting.

The call runs in the background. Then leave the session idle, with nothing
typed: Kaiku clears its chat before handing over the meeting or, in live
mode, each request. Don't run `kaiku join` in that session, as it and
Kaiku would wait for each other. `just dev` and `just business` refuse to
start while either one, or the Friday timer's call, is running. They do
not know about a `kaiku join` run by hand.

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

While somebody in `KAIKU_BUILDERS` is in the call, a request also waits
until Kaiku has transcribed them past it, in case they have started a
private story. If they leave or drop out, requests after that may wait
until the call ends.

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

## User stories

Any meeting, dev or business, can hold user stories: end users describing
how they work now, and how they would like to work.

**Kaiku records the whole call from when it joins**, not only the stories.
So every end user must agree to being recorded before Kaiku is let into
the room.

- **Start one** with "Kaiku, start user story build". Only the people in
  `KAIKU_BUILDERS` can, and nobody can until it is set. A name in the
  call does not prove who is speaking. The word "build" is needed, and
  can come before or after "user story". Another start while one is open
  is ignored.
- **Say where to build it** straight after, such as "Kaiku, start user
  story build in Turva". With no repository, it is Turva.
- **Finish it** with "Kaiku, stop user story" or "Kaiku, end user story",
  with or without "build". Anyone in the call can. With no stop, it runs
  to the end of the session.

Only what is said between the two is used. Claude writes each story to
`stories/<n>.md` in the meeting folder, following `procedure-story.md`.
When somebody mentions what they are showing on screen, it adds a
screenshot and a description. In live mode, each story is also written
soon after its stop, and again after the call.

**Stories are kept on this machine and never published.** Claude reads
them, with their screenshots, to write them up and to build from them.
"Kaiku issue" still works during a story, and opens an issue on Turva
with what was said around it. **Never say it during a story unless those
words can be public.**

After `KAIKU_KEEP_DAYS`, 90 by default, the clean-up deletes the
recordings, transcripts and screenshots, and keeps the written stories.

### Builds

**Every story is built**, as working Storybook screens with made-up data,
and a panel to step through them. It shows an idea, and does not change
the app. The build reads the private story and its screenshots, and puts
only the story's principles in what it builds: how the work would be
done, and nothing that could identify anybody.

Each story has a build of its own, which starts after the call, once the
final write-up has been checked. Kaiku does not wait for it. A dry run
starts none. Two settings in `.env` control builds:

- **`KAIKU_BUILDERS`** - who may start a story, by their names in the
  call, separated by commas.
- **`KAIKU_BUILD_REPOS`** - a JSON file of the approved repositories, kept
  outside this one. It lists each one's name, main checkout and any ways
  Whisper mishears it, as `kaiku/repositories.py` shows. Without it, only
  Turva is approved. Each repository also needs a build guide beside the
  `/build-user-story` skill in mark-house-style. Turva has one.

A repository that is not recognised, or not approved, means the story is
written up but not built.

Builds need mark-house-style in `~/github`, with its `scripts/install.sh`
run. Restart any Claude that was already running in a numbered worktree
afterwards. Until then, that worktree counts as in use.

**Kaiku uses a free numbered worktree**, such as `turva-3`, and never the
main checkout. It is free when there is no work in it, nobody has reserved
it, and no Claude is running there, or only its own with an empty chat and
prompt. With none free, Kaiku makes one. **Nothing limits how many it
makes**, and each has its own packages. To remove one, check that it has
no work you want, close its tmux session, and run `git worktree remove
<worktree>` from the main checkout. If that refuses, look at what is
there rather than forcing it.

`builds.json` in the meeting folder says how far each build has got. One
that failed or is waiting sends a banner. Put right what it says, then
run:

```bash
uv run kaiku build <meeting folder> <story number>
```

A build that started, or may have, is never sent again. If it says it may
have started, look in its worktree. If a build never finished, its
worktree may still be reserved. Once you are sure nothing is running
there, find its reservation and release it:

```bash
~/github/mark-house-style/scripts/worktree/worktrees.py list
~/github/mark-house-style/scripts/worktree/worktrees.py release <reservation>
```

To review and land a build:

1. **Read its report**, in that worktree's Claude session. It lists what
   was built, reused, left out and checked, and anything that looked
   private. `uv run kaiku check-build <build id>` runs Kaiku's own check
   again. It finds only the names and recording paths Kaiku knows, so a
   pass never replaces your review.
2. **Look at it in Storybook**, under `UsersStories/`. In Turva, run
   `./s/frontend storybook` in the worktree.
3. **Read every changed file for private details.** Nothing has been
   committed or published.
4. **Sign off anything new.** Each new component or prop is named in a
   footnote: "needs sign-off". Only a person signs one off and takes out
   its notes, and that must happen before it is merged.
5. **Use `/clear`, then `/crpd`.** The chat that writes the public pull
   request must not have read the story.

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
