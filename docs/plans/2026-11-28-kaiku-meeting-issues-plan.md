# Kaiku meeting issues plan

Kaiku (Finnish for echo) records Turva's Friday paired programming
sessions on VDO.Ninja and turns spoken requests into GitHub issues.
Anyone in the call says "Kaiku issue" and then what they want changed.
Today those requests live in people's memories and get lost. After the
call, Kaiku finds each request in the transcript, takes a screenshot of
what was on screen at that moment, works out which part of the Turva
codebase it is about, and opens an issue labelled `kaiku` for the team
to triage.

The processing is built first, as one command, `kaiku process <meeting
folder>`, run against a manually recorded test call. That lets every
step from transcription to issues be built and tested before the
hardest part exists. The bot that joins the call and records it comes
last. This plan is written from the brief Mark wrote in a voice
session, and keeps its decisions and its suggested layout.

## Open questions

- [x] **Should the Kaiku repository be private?** The brief says
      private, but `bailey-medics/Kaiku` is public today. - No: Kaiku is
      public. So nothing from a meeting goes in the repository: no
      recordings, transcripts, frames or names. Test fixtures are made
      up. Answered 28 November 2026.
- [x] **Which repository do the issues go in, and is it safe for them
      to be public?** The brief assumes Turva, `turva-uk/turva`, which
      is public. Each issue carries a screenshot of the app and a
      transcript of what people said. - Turva, as public issues, with
      the screenshot and the transcript. Answered in `/g`,
      28 November 2026.
- [x] **How does Kaiku reach Claude?** The plan first had the
      detect, capture and locate steps call the Claude API, billed per
      token. - Through the Claude Code subscription already on the box,
      as Digest does: Python types a prompt into a Claude Code session in
      tmux and waits on a busy flag kept by a hook. No API key, no
      `anthropic` SDK. Answered in `/g`, 28 November 2026.
- [x] **Which Claude Code session processes meetings?** - The `kaiku`
      session, where Kaiku is also developed. The handover waits up to
      60 minutes for it to be idle, as Digest does, then gives up and
      says so, because its `/clear` wipes the conversation there.
      Answered in `/g`, 28 November 2026.
- [x] **Does Kaiku open the issues by itself?** - Yes, straight onto
      Turva with the `kaiku` label as the draft marker, so the Friday
      flow runs with nobody at the keyboard. `--dry-run` is for tests.
      Answered in `/g`, 28 November 2026.
- [x] **Where does the room link live?** The repository is public, so
      it cannot go in it. - First answered as a git-ignored
      `.config.yaml`, then changed to a `.env` file: in `.env` at the
      checkout's root,
      git-ignored, which holds Kaiku's other settings too. Answered in
      `/g`, 28 November 2026.
- [x] **When does the Friday session start?** - 14:00 UK time. The timer
      joins at 13:58, and the bot leaves with nothing recorded if nobody
      joins within 45 minutes. Answered in `/g`, 28 November 2026.
- [x] **Which Whisper model runs at a sensible speed?** The dev box has
      24 cores, 60 GB of memory and no GPU, so Whisper runs on the CPU.
      - No fixed target: the model and its settings live in
      `.env`, so they can be changed as the team learns. Phase 2
      measures `small.en` and `medium.en` on the test call and records
      the results to guide the choice. Answered in `/g`,
      28 November 2026.
- [x] **How does the end-to-end trial reach Claude, when `/f` runs in
      the `kaiku` session?** The trial's handover types `/clear` into
      that session, which would wipe the run. - The trial is done by
      hand after the run: Phase 8 builds everything, and a person runs
      the trial and writes up what came out. Answered in `/g`,
      28 November 2026.
- [x] **Which Turva code does Claude search?** The checkout may be on a
      feature branch. - Turva's `main`, read from git after a fetch, so
      the answer matches what the team sees. Answered in `/g`,
      28 November 2026.
- [x] **How does the bot start?** By `kaiku join <room link>` typed by a
      person, or on a Friday schedule from a systemd timer. - A Friday
      systemd timer. Answered in `/g`, 28 November 2026.
- [x] **How long are recordings kept before deletion?** Phase 8 adds a
      clean-up command; it needs the number of days. - 90 days. Answered
      in `/g`, 28 November 2026.
- [x] **Are the other two developers happy to use VDO.Ninja for the
      sessions, and to be recorded?** Everyone in the call should know
      it is being recorded. - Build anyway: the code
      does not depend on it. Their agreement is needed before the Friday
      timer is switched on, so it is part of Phase 10's last step.
      Answered in `/g`, 28 November 2026.

## Before running /f

- [x] **Hold a ten minute test call on VDO.Ninja and save it** under
      `~/github/kaiku/recordings/<date>-test/`, with one audio file per
      person and the screen share as a video file. Done 28 November 2026,
      but short: 32 seconds of Mark alone, in
      `recordings/2026-11-28-test/`, recorded from the dev box by a
      throwaway script that watched the room's scene link in headless
      Chrome. That proved the bot can receive each stream separately.
      Mark chose to use the short recording for now, so Phase 2's speed
      figures are from 32 seconds, not ten minutes, and a longer call is
      still wanted before the figures guide a choice.
- [x] **Install ffmpeg on the dev box**: `sudo apt install ffmpeg`.
      Phase 4 needs it. Done 28 November 2026: ffmpeg 6.1.1.
- [x] **Create the `kaiku` label** on Turva. Done 28 November 2026,
      named `Kaiku` with a capital K and the description "Added from the
      Kaiku transcription bot". Phase 7 uses that exact name.

## Phase 1: Python project and the meeting folder

Lands in Kaiku, committed straight to `main` with `/cp`. Nothing here
records or sends anything, so it is safe on `main` on its own.

- [x] Add `recordings/` and `.env` to a new `.gitignore`, with the usual Python
      entries (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`,
      `.ruff_cache/`). This comes first so that no audio or video can
      ever be committed, as the brief asks. The repository is public, so
      the whole meeting folder stays out of git: transcripts, frames and
      drafted issues too.
- [x] Set the project up with `uv`, which is already on the box: a
      `pyproject.toml` for a package `kaiku` under `kaiku/`, Python 3.12
      or later, a `kaiku` console script, and dev dependencies `pytest`,
      `ruff` and `mypy`. `mypy` runs strict, so every function is typed.
- [x] Define the meeting folder in `kaiku/meeting.py`. A folder holds
      `meeting.json` and the media files it names:

      ```json
      {
        "date": "2026-12-04",
        "participants": [
          {"name": "Mark", "audio": "mark.webm", "started_at": "2026-12-04T14:00:03.120Z"}
        ],
        "screen": {"video": "screen.webm", "started_at": "2026-12-04T14:00:05.900Z"}
      }
      ```

      Load it into typed dataclasses, and refuse a missing file, a
      missing start time or a start time with no timezone, with a
      message naming the field. Everything later builds on this shape,
      so the joiner in Phase 9 writes the same file.
- [x] Read settings from a `.env` file at the checkout's root, which is
      git-ignored, because the repository is public and the room link
      must not be in it. A variable already set in the environment wins
      over the file. It holds `KAIKU_ROOM_LINK`, `KAIKU_ISSUE_REPO`
      (`turva-uk/turva`), `KAIKU_TURVA_PATH` (`~/github/turva`), the
      Whisper settings (`KAIKU_WHISPER_MODEL`,
      `KAIKU_WHISPER_COMPUTE_TYPE`, `KAIKU_WHISPER_BEAM_SIZE`) and
      `KAIKU_KEEP_DAYS` (90). Commit `.env.example` with placeholders and
      the defaults, and refuse a missing or malformed setting with its
      name. Read it with `python-dotenv`, into one typed settings object.
- [x] Add `kaiku process <meeting folder>` with `argparse`, which for now
      loads and checks the folder and says what it found. Later phases
      add their step to it.
- [x] Add `just test` running `uv run pytest` beside the existing bats
      tests, and `just lint` running `ruff check`, `ruff format --check`
      and `mypy`. Update `CLAUDE.md`'s "For the shared skills" section
      with both.
- [x] Tests for the meeting folder: a good folder loads, and each
      missing field is refused with its name.

## Phase 2: Transcription

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] In `kaiku/transcribe/`, run faster-whisper on each participant's
      audio file. Pass "Kaiku issue" in the initial prompt, so Whisper
      expects the word, and ask for word timestamps. Each file belongs
      to one person, so each word carries its speaker for free.
- [x] Write each transcript to `<meeting folder>/transcripts/<name>.json`
      and reuse it on a later run, because transcription is the slow
      step. A `--fresh` flag runs it again.
- [x] Every Whisper setting comes from `.env`, so it can be tuned
      without a code change: `KAIKU_WHISPER_MODEL` (default `small.en`),
      `KAIKU_WHISPER_COMPUTE_TYPE` (default `int8`, for the CPU) and
      `KAIKU_WHISPER_BEAM_SIZE` (default 5). Run both `small.en` and
      `medium.en` on the test call and record, in this step, the time
      each took and how well each heard "Kaiku". Done on the 32 second
      test call, times including loading the model: `small.en` took 3.8
      seconds, `medium.en` 8.8 seconds. Both heard "Kaiku" and "Kaiku
      issue" every time; `medium.en` punctuated better and got one
      phrase right that `small.en` misheard. At that rate
      `medium.en` would take roughly 15 to 20 minutes per person for an
      hour, so either fits. `small.en` stays the default until a longer
      call says otherwise. Found while building: faster-whisper 1.2
      fails with PyAV 16 and later, which dropped the `metadata_errors`
      option it passes, so `pyproject.toml` pins `av<16`.
- [x] Tests run against a stand-in for the Whisper model, so the suite
      needs no model download: the words and times it returns land in
      the JSON with the right speaker.

## Phase 3: One timeline, and finding "Kaiku issue"

Lands in Kaiku, committed straight to `main` with `/cp`. Pure Python,
with no model or network.

- [x] In `kaiku/transcribe/timeline.py`, merge the per-person
      transcripts into one timeline. Each word's time becomes a meeting
      time: its time in the file plus that file's `started_at`, less the
      earliest `started_at`. Sort by meeting time.
- [x] In `kaiku/detect/trigger.py`, find each "Kaiku issue". Match the
      word loosely, because Whisper will mis-hear it: "Kaiku", and near
      misses such as "Kaiko", "Kyku", "Kiku" and "Kai koo", when the next
      word is "issue". Use a small edit-distance check rather than a
      fixed list, and keep the threshold in one constant.
- [x] Found while building: on the test call, the word before "Kaiku"
      joined with it into a near miss of its own, so one request was
      counted twice. Two words are now joined only when the second does
      not already sound like "Kaiku" alone, and a test covers it.
- [x] Only the trigger counts. Kaiku never guesses at an issue from
      general conversation, as the brief decided.
- [x] Tests: two speakers whose files start three seconds apart merge in
      the right order; each near miss is found; "Kaiku" without "issue",
      and "issue" without "Kaiku", are not.

## Phase 4: The screenshots

Lands in Kaiku, committed straight to `main` with `/cp`. Needs ffmpeg,
which the human installs before the run.

- [x] In `kaiku/frames/`, take a frame from the screen share at each
      trigger's meeting time, less the screen file's offset, with
      `ffmpeg -ss <time> -i screen.webm -frames:v 1`. Save it as
      `<meeting folder>/frames/<n>.png`. Refuse clearly when ffmpeg is
      missing, rather than falling back to something else.
- [x] Write `<meeting folder>/triggers.json`: for each trigger, its
      number, meeting time, speaker, the frame's path, and the timeline
      from that trigger up to the next one, as speaker-labelled lines
      with times. This is everything Claude needs, in one file.
- [x] Tests: the time passed to ffmpeg allows for the screen's start
      offset; a missing ffmpeg is refused with the install command; the
      window for each trigger stops at the next trigger.
- [x] Found while building: on the test call the frame was sharp and
      readable at 1536 by 752, but the mouse pointer was not in it. The
      browser's screen share leaves the pointer out, so the brief's habit
      of hovering over the element does not show in the frame yet.
      Saying the element's name out loud still works. Phase 9 should
      check whether the sharer can include the pointer.

## Phase 5: Claude's procedure for a meeting

Lands in Kaiku, committed straight to `main` with `/cp`. Claude reaches
Kaiku through the Claude Code subscription, as Digest does, not the API.

- [x] Write `procedure.md`: what Claude does with a meeting folder. For
      each trigger in `triggers.json`: decide where the request and its
      discussion end (there is no closing phrase, as the brief decided);
      look at the frame and say which page of Turva is showing and which
      element is discussed; search Turva's `main` for the likely file
      and component, reading it from git after `git fetch`, with
      `git grep <text> origin/main` and `git show origin/main:<path>`,
      whatever branch the checkout is on; and write `requests/<n>.json` with a short
      title, a one or two sentence summary, who raised it, the end time,
      the exact transcript lines, the page, the element, the file and
      why. Only the trigger counts: never raise an issue from general
      conversation.
- [x] Add `kaiku check <meeting folder>`, which checks every
      `requests/<n>.json` against the shape `procedure.md` sets, and
      names the file and field that is wrong.
- [x] Add `.claude/hooks/busy.sh` and wire it in `.claude/settings.json`
      as Digest does: a `UserPromptSubmit` hook sets
      `~/.local/state/kaiku/busy` to the time the turn began, and a
      `Stop` hook clears it. Unlike Digest's, it is not gated on an
      environment variable, because the `kaiku` session is started by
      the shared scripts: any turn in a Kaiku session is busy, which is
      what the handover needs to know.
- [x] In the same `.claude/settings.json`, allow what the procedure needs
      without a prompt, so an unattended run never stops at one:
      `Read(/recordings/**)`, `Write(/recordings/**)`,
      `Bash(uv run kaiku check *)`, and in the Turva checkout only
      `git fetch`, `git grep`, `git show` and `git ls-tree`. Deny any
      other command or write in the Turva checkout.
- [x] Tests: `kaiku check` accepts a good request and refuses each missing
      field; `busy.sh set` writes the flag, `busy.sh clear` removes it,
      and both always exit 0 and print nothing.

## Phase 6: Handing a meeting to Claude

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] Add the handover to `kaiku process`, after the frames, following
      `scripts/digest-run` in Digest: wait until the `kaiku` tmux
      session's busy flag is clear, type `/clear`, then type a prompt to
      follow `procedure.md` for the meeting folder, with
      `tmux send-keys`. Wait for the flag to be set, then cleared. Treat
      a flag older than six hours as left over from a crash.
- [x] `/clear` wipes the conversation in the `kaiku` session, which is
      also where Kaiku is developed. So if a person is working there,
      wait up to 60 minutes, as Digest does, then stop and say the
      meeting was not processed. Running `kaiku process` again later
      picks it up.
- [x] Start the `kaiku` session first if it is not running, so Remote
      Control shows it. Changed while building: it is started as the boot
      script starts it, `tmux new-session -d` running `claude --continue
      --remote-control kaiku`, because `just -g claude-session`'s script
      attaches to the session, which needs a terminal.
- [x] After Claude finishes, run `kaiku check`, and stop with its message
      if a request is malformed.
- [x] Tests run against a stand-in `tmux` on the path: nothing is typed
      while the flag is set; `/clear` comes before the prompt; a stale
      flag is ignored; the wait gives up after its limit.

## Phase 7: The issues

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] In `kaiku/publish/`, render each request as an issue: the short
      title; the summary; the screenshot; the suspected file and
      component; who raised it, with the meeting date and time; and the
      exact transcript in a collapsed `<details>` section.
- [x] `kaiku process` opens the issues itself, on the repository named
      in `KAIKU_ISSUE_REPO`, which is Turva: `gh issue create --label Kaiku`, the label's exact name on Turva,
      then `gh issue edit <number> --attach <frame>`, the attachment
      method already used on the dev box. The `kaiku` label marks them
      as drafts until triage. `--dry-run` writes them into
      `<meeting folder>/issues/` instead, and opens nothing.
- [x] Record each issue's number in its request, so a second run skips
      it rather than opening a duplicate.
- [x] Tests: the rendered body holds each part; a request already
      published is skipped; `--dry-run` calls no `gh`; `gh` is called
      with the label and the attachment, against a stand-in `gh` on the
      path.

## Phase 8: The whole run on the test call

Lands in Kaiku, committed straight to `main` with `/cp`.

- [ ] **A person's step, after the run: `/f` leaves it unticked and
      reports it**, because the handover types `/clear` into the `kaiku`
      session that `/f` runs in. Run `kaiku process --dry-run
      recordings/<date>-test`, and check each "Kaiku issue" in the test
      call came out as one issue with a sensible screenshot and file.
      Write what came out, and anything that went wrong, into this step.
      Use `--dry-run`: the test call's requests are not real work, so
      they do not belong on Turva.
- [x] Add `kaiku clean`, which deletes meeting folders older than the
      `KAIKU_KEEP_DAYS` in `.env`, 90 by default, and says what it
      deleted. Phase 10's timer runs it after each meeting.
- [x] Add a short `README.md` saying how to record a meeting by hand,
      fill in `meeting.json`, set up `.env`, and run
      `kaiku process`.

## Phase 9: The bot joins and records

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] In `kaiku/joiner/`, use Playwright to drive Chromium on the dev
      box. Add `playwright` as a dependency and a `just browser` recipe
      that runs `uv run playwright install chromium`. The bot opens the
      room link in `KAIKU_ROOM_LINK` as a view-only participant, with no
      camera or microphone of its own.
- [x] Record each participant's audio and the screen share with the
      browser's `MediaRecorder`, one recorder per stream, and hand each
      chunk to Python through `page.expose_binding` as it is made, so it
      is written to disk at once. A crashed tab then loses seconds, not
      the meeting, as the brief's risks ask.
- [x] Write `meeting.json` in the Phase 1 shape as streams arrive, with
      each file's start time taken when its first chunk lands, and each
      participant's name from VDO.Ninja's label for their stream.
- [x] Add `kaiku join`, which joins the configured room. If nobody else
      joins within 45 minutes, it leaves and records nothing.
- [x] Tests for what runs without a browser: chunks append to the right
      file, and `meeting.json` gets each start time. Joining a real room
      needs the network and people, so it is checked in Phase 10.
- [x] Changed while building: the bot drives the Google Chrome already on
      the box, through Playwright's `chrome` channel, so no `just browser`
      recipe or Chromium download is needed. `KAIKU_ROOM_LINK` should be
      the room's view-only scene link, `?scene=0&room=<room>`. A person's
      name is read from the stream's label where VDO.Ninja exposes one,
      otherwise the stream id is used, which the Phase 10 call should
      check; `meeting.json` can be edited by hand to fix a name. The
      recorder is the one that recorded the test call; `kaiku join`
      itself was checked against an empty room, where it left with
      nothing recorded.

## Phase 10: The bot finishes, hands over, and runs on Fridays

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] When everyone else has left the room, close the recorders, finish
      `meeting.json`, close the browser, then run `kaiku process` on the
      folder, which opens the issues, then `kaiku clean`.
- [x] Add a systemd user service and timer in `systemd/`: `kaiku-join`,
      on `OnCalendar=Fri *-*-* 13:58:00 Europe/London`, two minutes
      before the 14:00 session, running `kaiku join` from the checkout.
      Add `just timer-install` and `just timer-remove`, which copy the
      units to `~/.config/systemd/user/` and enable or disable the
      timer. The run adds the recipes but does not enable the timer:
      that makes the dev box join calls on its own, which is for a
      person to switch on.
- [ ] **A person's step, after the run: `/f` leaves it unticked and
      reports it.** Create `.env` from `.env.example`
      with the Friday room's VDO.Ninja link. Hold a second test call
      with the bot in the room and one person recording by hand, with
      `kaiku join` started by hand, and compare
      the two: does the bot have every stream, and do its start times
      line up the transcripts as well as the manual ones? Write the
      answer here. Then, if it worked and the other two developers have
      agreed to use VDO.Ninja and to be recorded, run
      `just timer-install`.
- [x] Tests: the finish is triggered when the last stream ends, and not
      while one is still live; the timer's `OnCalendar` is Friday 13:58
      London time.
- [x] Found while building: a meeting finishes once no stream has been
      live for two minutes, so a dropped connection that comes straight
      back does not end it. `kaiku join --dry-run` passes through to
      processing, so the test call can be recorded and processed without
      opening issues on Turva. Phase 9's no-show test was rewritten,
      because once people have come and gone the meeting now finishes;
      it still checks that the 45 minute no-show rule does not apply once
      someone has joined.

## Decisions

- **Processing first, the joiner last.** Recording WebRTC from a
  headless browser is the riskiest part, as the brief says. Building
  `kaiku process` against a manual recording first means every other
  step works, and can be used with a hand-recorded meeting, even if the
  joiner takes longer.
- **One file per person, not one mixed recording.** Speaker labels then
  come free from the file, with no diarisation, at the cost of lining
  the files up by start time, which Phase 3 does and Phase 10 checks.
- **Python does the mechanical steps; Claude Code does the judgement.**
  Transcription, the timeline, the triggers, the frames and publishing
  are code that can be tested. Where a request ends, what the frame
  shows and which file it means are judgements, handed to Claude Code
  in the `kaiku` session with `procedure.md`, as Digest hands over its
  nightly runs. It uses the subscription already on the box, needs no
  API key, and a run can be watched from the phone through Remote
  Control.
- **Issues go straight to Turva, as drafts.** GitHub issues have no
  draft state, so the `kaiku` label marks them, as the brief decided.
  Triage means removing the label to accept, or closing the issue to
  reject. `--dry-run` is for tests and trial runs.
- **Recordings never leave the dev box.** They are git-ignored from
  Phase 1, and only the frames chosen for issues, with their transcripts,
  are sent anywhere. Kaiku's repository is public, so its tests use
  made-up meetings, never a real one, and the room link lives in the
  git-ignored `.env`.
