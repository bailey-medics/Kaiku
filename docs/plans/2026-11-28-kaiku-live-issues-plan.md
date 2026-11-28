# Kaiku live issues plan

Kaiku opens its issues only after the meeting. It records the call, waits
until everyone has left, then transcribes the whole meeting and hands it
to Claude. The issues arrive long after the call, and nobody in the
meeting can see a request has been caught. This plan adds a live mode:
Kaiku listens to the call as it is recorded, and opens an issue a minute
or so after someone says "Kaiku issue". Anything said about it later is
added to the issue after the call.

Live mode sits beside the after-the-event mode, never in place of it. A
setting, `KAIKU_MODE`, chooses between them, and it defaults to `after`
until live mode has worked on a real meeting. Live mode reuses the
after-the-event run as its final pass. Once everyone has left, the whole
meeting is transcribed again, Claude reads it once, and each live issue
is tidied rather than opened twice. Any request the live pass missed is
opened then. So a bad live run costs nothing that the final pass does not
put right. The plan starts with a smaller change that helps both modes:
each issue's screenshot is zoomed in on what was being discussed. It
ends with a second purpose beside dev meetings: business meetings, where
"Kaiku action for <person>" adds a to-do to a private Google Sheet, and
the actions reported done are ticked off at the end of the meeting.

## Open questions

- [x] **How long are the chunks, and how much do they overlap?** The
      suggestion is 30 seconds of new audio, with 10 seconds of overlap on
      each side, so a "Kaiku issue" split across two chunks is still
      heard whole. Longer chunks transcribe more accurately but arrive
      later. - 30 seconds, with 10 seconds of overlap. Answered in `/g`,
      28 November 2026.
- [x] **How long does Kaiku wait after a trigger before drafting the
      issue?** The suggestion is until the speaker has been quiet for
      15 seconds, or 90 seconds have passed, whichever comes first. The
      request is usually explained just after the trigger. - As
      suggested: 15 seconds of quiet, or 90 seconds at most. Answered in
      `/g`, 28 November 2026.
- [x] **How often does Kaiku look for more about the open issues?** The
      suggestion is every 5 minutes, and only when an open issue exists
      and new speech has arrived since the last look. Each look is one
      Claude turn. - Never during the call: later detail is added to the
      issues only at the final pass. Phase 6 now builds only the
      republishing step the final pass needs, and
      `KAIKU_LIVE_UPDATE_MINUTES` is dropped. Answered in `/g`,
      28 November 2026.
- [x] **What happens when Whisper falls behind the call?** The
      suggestion is to carry on behind and print how far behind it is.
      The final pass still catches every request, so falling behind
      delays the live issues but never loses one. - Carry on behind,
      transcribing every chunk in order. Answered in `/g`,
      28 November 2026.
- [x] **Does the live pass use the same Whisper model as the final
      pass?** - No: a separate `KAIKU_LIVE_WHISPER_MODEL`, defaulting to
      `base.en`, which is about twice as fast as `small.en`. The final
      pass keeps `KAIKU_WHISPER_MODEL`. Answered in `/g`,
      28 November 2026.
- [x] **How is the live test call in Phase 8 run, since `/f` cannot
      hold a call?** - It moves after the run, as a job for Mark under
      "After the run". Phase 8 writes the README only. Answered in `/g`,
      28 November 2026.
- [x] **Does a live issue update notify anyone?** Each body edit on
      GitHub notifies the people watching Turva's issues. The suggestion
      is to accept that, because the `Kaiku` label already marks the
      issues as drafts. - Accept it, and edit the body directly. With
      updates only at the final pass, each issue is edited at most once.
      Answered in `/g`, 28 November 2026.
- [x] **Must the bot test call happen before `/f`?** - No: Mark will
      hold it later. It moves to "After the run", ahead of the live test
      call. Answered 28 November 2026.
- [x] **Should the issue's screenshot be zoomed in on what was being
      discussed?** The frame is already the screen share alone, with no
      camera tiles. - Yes: the issue shows a crop around the element
      instead of the whole screen share, falling back to the whole frame
      when Claude cannot place the element. Added as Phase 1, because it
      helps the after-the-event mode straight away. Answered
      28 November 2026.
- [x] **Where does business mode keep its actions?** - A private
      Google Sheet, one row per action, with a Status dropdown people can
      also change by hand. A Sheet rather than a Doc, because the Docs
      API does not reliably report a ticked checkbox, and a Sheet's cells
      are read back exactly. Answered 28 November 2026.
- [x] **How does Kaiku know a meeting is a business meeting?** The
      suggestion is a separate room, in `KAIKU_BUSINESS_ROOM_LINK`, with
      its own timer, so the purpose never depends on Whisper hearing a
      spoken "business meeting". - The same room as now, in
      `KAIKU_ROOM_LINK`, at other times. A business timer of its own runs
      `kaiku join --purpose business`, so the purpose still never depends
      on what Whisper hears. Answered 28 November 2026.
- [x] **When does a request or an action get a screenshot?** - Only
      when a screen was being shared at the time. With no screen share,
      neither issues nor business actions get one, and nothing says one
      is missing. Business actions get one too when a screen was shared.
      Answered 28 November 2026.
- [x] **How does a business action's screenshot reach the sheet?** A
      cell cannot hold an uploaded image from a program. The suggestion
      is to upload the crop to a private Google Drive folder and put its
      link in a Screenshot column. Service accounts may have no Drive
      storage of their own, so the folder may need to be on a shared
      drive. The alternative is no screenshots in the sheet. - Upload
      it to a private Drive folder and link it in the Screenshot column.
      Answered in `/g`, 28 November 2026.
- [x] **When is the business meeting?** The business timer needs a day
      and time, as the Friday timer has 13:58 UK time. - At varying
      times until the team settles a slot, so there is no business timer.
      Mark messages Claude in the `kaiku` session, and Claude runs
      `just business`, which starts the join in the background. Answered in `/g`, 28 November 2026.
- [x] **How long are business recordings kept?** The suggestion is to
      delete the audio once the sheet is updated, and keep the
      transcript for `KAIKU_KEEP_DAYS`, because business talk is more
      sensitive than a dev session and the sheet holds what matters. -
      As dev meetings are: everything for `KAIKU_KEEP_DAYS`, then
      `kaiku clean` deletes the folder. Nothing extra is deleted, so no
      step is irreversible. Answered in `/g`, 28 November 2026.
- [x] **Does a business meeting also listen for "Kaiku issue"?** The
      suggestion is no: business meetings write only to the sheet, so
      nothing from one can reach Turva's public issues by mistake. -
      Yes: a business meeting listens for "Kaiku issue" too, and opens
      Turva issues exactly as a dev meeting does. Answered in `/g`, 28 November 2026.
- [x] **Does business mode run live, or only after the call?** The
      suggestion is after the call only. Actions are not urgent during
      the meeting, and the end-of-meeting review needs the whole
      transcript anyway. - Everything live when `KAIKU_MODE=live`:
      issues, new actions and "Kaiku done" ticks all happen during the
      call. The review of open actions the meeting reported done, without
      a "Kaiku done", still happens at the final pass. Built as Phase 11.
      Answered in `/g`, 28 November 2026.
- [x] **Are owners told about their new actions?** A sheet cannot notify
      people when a program fills a cell. The suggestion is to leave
      that for later, perhaps an email after each meeting, and name the
      owner in the sheet only. - Not
      now: the Owner column names the person, and telling owners is
      left for a later plan. Answered in `/g`, 28 November 2026.

## Phase 1: A zoomed screenshot in each issue

- [x] In `kaiku/frames`, read each frame's width and height when it is
      taken, and write them into its `triggers.json` entry as
      `frame_size`, so Claude can give a box in the frame's own pixels.
- [x] Add a "Crop the frame" step to `procedure.md`, after "Look at the
      frame": Claude writes a `crop` in `requests/<n>.json`, as
      `{"x", "y", "width", "height"}` in pixels, around the element the
      request is about, with some of the page around it so a reader can
      see where it sits. Where the element cannot be placed, `crop` is
      `null` and `seen` says why. Add it to the example request.
- [x] Make `kaiku check` accept a `crop` only when it lies inside the
      frame, and widen any box smaller than 480 by 320 pixels about its
      centre, kept inside the frame, so a crop is never a few unreadable
      pixels. `kaiku check` writes the widened box back to the request.
- [x] Cut the crop with ffmpeg's `crop` filter into `frames/<n>-crop.png`
      in `kaiku/frames`, and attach that to the issue in `kaiku/publish`
      in place of the whole frame, with the caption "The shared screen
      when the request was made, zoomed in on <element>". With no crop,
      attach the whole frame as now. A dry run links the crop in
      `issues/<n>.md` the same way.
- [x] Make the screen share optional: `meeting.screen` becomes optional
      in `kaiku/meeting.py`, and a trigger said while no screen was being
      shared gets no frame, no `frame_size` and no crop. Its entry in
      `triggers.json` has `frame` set to `null`, `procedure.md` tells
      Claude to write `page`, `element` and `crop` from what was said
      only, and its issue has no image and no screenshot sentence. A
      screen share that started after the trigger, or ended before it,
      counts as no screen share.
- [x] Tests: a meeting with no screen share, a trigger before the
      share starts, the frame size is written, a box outside the frame fails
      the check, a small box is widened and stays inside, the crop
      command's arguments, and which image `publish` attaches with and
      without a crop.

## Phase 2: The mode setting

- [x] Add `KAIKU_MODE` to `kaiku/settings.py` as a `Literal["after",
      "live"]`, defaulting to `after`, and to `.env.example` with a line
      saying what each mode does. Any other value fails with a
      `SettingsError` naming the two allowed.
- [x] Add the live tuning settings, each a positive number with the
      defaults the open questions settle: `KAIKU_LIVE_CHUNK_SECONDS` (30),
      `KAIKU_LIVE_OVERLAP_SECONDS` (10), `KAIKU_LIVE_QUIET_SECONDS` (15)
      and `KAIKU_LIVE_WAIT_SECONDS` (90). They are
      settings rather than constants so the team can tune them without a
      code change, as with the Whisper settings. Add
      `KAIKU_LIVE_WHISPER_MODEL` too, defaulting to `base.en`, so the live
      pass can keep up while the final pass keeps the more accurate
      `KAIKU_WHISPER_MODEL`.
- [x] Give `kaiku join` a `--live` and an `--after` flag, as a mutually
      exclusive group, overriding `KAIKU_MODE` for one run. The Friday
      timer passes neither, so it follows `.env`.
- [x] In live mode, until Phase 5 lands, `kaiku join` prints that live
      mode is not built yet and records in `after` mode. This keeps the
      phase safe on `main`: a `.env` set to `live` early still records
      the meeting.
- [x] Tests in `tests/test_settings.py` and `tests/test_cli.py`: the
      default, both values, a bad value, the flags overriding the
      setting, and live mode falling back.

## Phase 3: Transcribing a growing recording in overlapping chunks

- [x] Add `kaiku/live/chunks.py`. Given a stream's growing `.webm`, the
      next chunk's start and the settings, it cuts the audio from
      `start - overlap` to `start + chunk + overlap` with ffmpeg into a
      temporary WAV in the meeting's `live/` folder, and hands it to
      `transcribe_audio` in `kaiku/transcribe/whisper.py`, with a model
      made from `KAIKU_LIVE_WHISPER_MODEL`. A chunk is
      only cut once the file holds audio up to `start + chunk +
      overlap`, read with `ffprobe`. ffmpeg decodes from the start
      rather than jumping, as `kaiku/frames` already does, because a
      browser's recording has no index.
- [x] Keep only the words whose middle falls inside the chunk's own
      `start` to `start + chunk` span, and shift their times back to the
      file's time. The overlap gives Whisper context on both sides, and
      the middle rule means each word is kept by exactly one chunk, so
      nothing is counted twice and nothing split by an edge is lost.
- [x] Save each stream's words as they arrive to
      `live/transcripts/<name>.json`, in the shape `kaiku/transcribe`
      already reads, so the trigger finder and the timeline need no
      change.
- [x] Measure the speed on the test call in `recordings/2026-11-28-test`
      and print it: seconds of audio transcribed per second of work. Write
      the figure into this step. Built as `kaiku speed <meeting folder>`.
      On the test call, `base.en` ran at 19.2 seconds of audio per second
      of work on the dev box's 24 processor threads, and heard the same
      46 words in 30 second chunks as `small.en` did over the whole file.
      So one speaker keeps up many times over; a full meeting with
      several speakers is still to be measured in the live test call. Below 1, Whisper cannot keep up with one
      speaker. Kaiku then carries on behind, transcribing every chunk in
      order, and the listener prints how many seconds behind the call it
      is after each pass.
- [x] Tests in `tests/test_live_chunks.py`, with a fake Whisper model and
      a short audio file ffmpeg makes in the test: the cut times, the
      middle rule at both edges, a word straddling an edge kept once,
      and a chunk waited for until the file is long enough.

## Phase 4: The live listener finds requests

- [x] Add `kaiku/live/listener.py`, run by `kaiku join --live` on its own
      thread beside the recorder, because Whisper is busy on the
      processor for seconds at a time. Each pass transcribes the next
      chunk of every stream that has one, rebuilds the timeline with
      `build_timeline`, and runs `find_triggers` over it.
- [x] Number the triggers in the order they are found, and keep each
      number for good in `live/triggers.json`. A trigger already known is
      matched by speaker and a time within 2 seconds, so a second look at
      the same words never makes a second request.
- [x] Mark a trigger ready once its speaker has been quiet for
      `KAIKU_LIVE_QUIET_SECONDS`, or `KAIKU_LIVE_WAIT_SECONDS` have
      passed since it, whichever comes first. A trigger from another
      person in the meantime does not end it, because a reply often adds
      to the request.
- [x] When a trigger is ready, take its frame from the growing screen
      file with `extract_frame` if a screen is being shared, and write its entry, with the lines from
      the trigger onwards, in the shape `write_triggers` writes.
- [x] Until Phase 5 lands, `kaiku join --live` starts the listener and
      says the issues are opened after the call, which they still are.
      On the test call, the listener found its one request at 16.0
      seconds, where the whole-file pass finds it at 16.2.
- [x] Tests in `tests/test_live_listener.py`, with made-up timelines:
      numbering, the same trigger seen twice, both readiness rules, and a
      second trigger while the first is waiting.

## Phase 5: Live issues

- [x] Add a "One request, during the meeting" section to `procedure.md`:
      Claude writes `requests/<n>.json` for the one trigger it is given,
      exactly as it does after the meeting, and runs `kaiku check`. Give
      `kaiku/handover.py` a prompt for it, naming the meeting folder and
      the trigger's number.
- [x] Hand each ready trigger to Claude from a queue on a third thread,
      one at a time, so the listener carries on transcribing while Claude
      works. The handover waits for the `kaiku` session to be idle, as
      now, so a person using the session delays the live issues and
      never loses them.
- [x] Open the issue as `publish` already does, for that one request.
      Saving the issue's number in the request is what the final pass
      reads to know it exists.
- [x] Remove Phase 2's fallback: `kaiku join --live` now opens issues
      live. With `--dry-run`, the issues are drafted into `issues/<n>.md`
      as now.
- [x] Found while building: running today's final pass after a live
      meeting would open each live request a second time, because Claude
      rewrites `requests/<n>.json` without its `issue` number. So until
      Phase 7 matches live issues, a live meeting skips the final pass
      and says so. Phase 7 removes that skip.
- [x] Tests: the queue hands over one trigger at a time in order, a
      failed handover is printed and leaves the trigger for the final
      pass, and the fallback message is gone.

## Phase 6: Republishing an edited request

- [x] Give `kaiku/publish` an `update` step, for the final pass in
      Phase 7: for a request that already has an `issue` and whose
      content has changed since it was published, rewrite the issue's
      title and body with `gh issue edit`. Save a hash of the published
      title and body in the request as `published_hash`, so an unchanged
      request is never edited. Keep the screenshot by reading the current
      body with `gh issue view --json body` and carrying its image line
      over, because the image lives in the body. Add a line saying the
      issue was updated after the meeting.
- [x] A request published before `published_hash` was kept is left
      alone, because there is nothing to compare it with. `gh issue edit
      --attach` appends the picture to the body, so the image line
      carried over is the `<img>` or `![...]` line in the current body.
- [x] Tests: an edited request is republished once, the image line
      survives the edit, an unchanged request is not touched, and a
      request with no `issue` is left to the opening step.

## Phase 7: The final pass after a live meeting

- [x] Remove Phase 5's skip in `kaiku join`, so a live meeting runs
      this final pass.
- [x] When a live meeting ends, run `kaiku process` as now. It
      transcribes the full recordings again, because whole-file
      transcription is more accurate than chunks.
- [x] Before writing `triggers.json`, match each trigger the final pass
      finds to a live one, by speaker and a time within 5 seconds, and
      keep the live number. A trigger with no live match takes the next
      free number. A live trigger the final pass does not find is kept
      too, and named in the output, because an issue already exists for
      it.
- [x] Add a "Final pass after a live meeting" section to `procedure.md`.
      Claude rewrites each existing request from the whole transcript,
      keeping its `issue` number, and writes new requests for any it
      missed. Later talk about a request, from after its first draft, goes
      into that request here: this is the only time a live issue is
      updated. `publish` then updates the existing issues with the
      Phase 6 step and opens the new ones.
- [x] Found while building: Claude may drop `issue` when it rewrites a
      request, which would open it a second time. So `kaiku process`
      saves each request's `issue`, `issue_url` and `published_hash`
      before the handover and puts back any that go missing.
- [x] Tests: matching within and outside the 5 seconds, a missed trigger
      numbered after the live ones, an extra live trigger kept, and no
      duplicate issue for a matched request.

## Phase 8: The meeting purpose

- [x] Add a purpose, `dev` or `business`, as a `Literal` in
      `kaiku/settings.py`. `kaiku join --purpose business` joins the same
      room, `KAIKU_ROOM_LINK`, and the purpose is written into
      `meeting.json`, defaulting to `dev` when it is missing, so every
      meeting recorded before this phase still processes as it did.
- [x] Generalise `kaiku/detect/trigger.py`: the word after "Kaiku" comes
      from the purpose's list, `issue` for dev, and `issue`, `action` and
      `done` for business, and each trigger records which `kind` it is. The
      loose matching of the name stays exactly as it is.
- [x] Take frames and crops for business triggers too, as Phase 1 does
      for dev ones, and only when a screen was being shared.
- [x] Add a `business` recipe to the `justfile` that starts
      `kaiku join --purpose business` in the background with
      `systemd-run --user --unit kaiku-business`, and returns at once.
      Claude runs it when Mark messages the `kaiku` session to start a
      business meeting. It must not run in the foreground there: the
      join ends by handing the meeting to that same session, which waits
      for the session to be idle. Add `business-stop`, which touches the
      meeting's `STOP` file, for a meeting that will not end by itself.
      No timer until the team settles a time. Allow `just business` and
      `just business-stop` in `.claude/settings.json`, so starting one
      never waits on a permission prompt.
- [x] Until Phase 10 lands, a business meeting is recorded and
      transcribed, then `kaiku process` prints that business mode is not
      built yet and stops, opening nothing. This keeps the phase safe on
      `main`.
- [x] Tests: the purpose setting and flag, the business room link being
      the dev one, an
      old `meeting.json` reading as dev, each purpose's trigger words and
      kinds, a meeting with no screen share, and the business fallback.

## Phase 9: The Google Sheet

- [x] Add `kaiku/sheet.py`, using `gspread` with a Google service
      account, as the one place Kaiku reads and writes the sheet. It
      reads every action row, appends new rows, and sets a row's Status,
      Done on and Evidence. Settings: `KAIKU_SHEET_ID`, and
      `KAIKU_GOOGLE_KEY` for the key file's path, defaulting to
      `~/.config/kaiku/google-key.json`, which is outside the repository. Add
      `gspread` with `uv add`, and to the words in `cspell.config.json`.
- [x] The sheet's columns, in order: ID, Action, Owner, Due, Status,
      Raised on, Raised by, Done on, Evidence, Meeting, Screenshot. Status is one of
      Open, Done or Dropped. Add `kaiku sheet-check`, which writes the
      header and the Status dropdown into an empty sheet, and in a sheet
      that has them, checks they are as expected and names any
      difference.
- [x] Owners are written by name. Names are matched to the people in
      the call through `~/.config/kaiku/people.json`, a map of each
      speaker's name to the name used in the sheet, kept outside the
      repository because it names real people.
- [x] The people map's path is a setting too, `KAIKU_PEOPLE`, with that
      default. With no map, owners are written as they were heard. IDs
      are whole numbers, one more than the highest so far, so a row typed
      by hand with its own ID does not clash. `kaiku sheet-check` checks
      the header; gspread cannot read a dropdown back, so it is only
      written, into an empty sheet.
- [x] Tests in `tests/test_sheet.py`, with a fake `gspread` worksheet:
      reading rows, appending, ticking a row, a row ID that does not
      exist, and `sheet-check` on an empty sheet, a good one and a wrong
      header. No test reaches Google.

## Phase 10: Business meetings fill the sheet

- [x] A business meeting's `issue` triggers go through the dev path,
      `procedure.md` and the issue publisher, unchanged. Its `action` and
      `done` triggers then go to Claude in a second handover, so each
      procedure stays about one thing.
- [x] Before the business handover, `kaiku process` writes `actions-open.json`
      into the meeting folder: every Open row from the sheet. Then the
      prompt names `procedure-business.md` instead of `procedure.md`.
- [x] Write `procedure-business.md`. For each `action` trigger, Claude
      writes `actions/<n>.json`: the action, the owner (one of the
      people in `people.json`, or "unknown"), the due date if one was
      said, and the lines it came from. For each `done` trigger, and for
      each open action the transcript clearly reports as finished,
      Claude writes an entry in `ticks.json`: the action's ID and the
      exact quote that shows it is done. An action that is unclear is
      not ticked. It is listed in `ticks.json` as `unsure`, with the
      quote, so a person can decide.
- [x] Extend `kaiku check` for business meetings: every action has the
      fields, every tick names an ID in `actions-open.json`, and every
      quote appears word for word in the transcript.
- [x] Add the business publisher: append each new action as an Open
      row, set each ticked row to Done with its date and quote, and add
      the `unsure` ones to that row's Evidence as a note without
      changing its Status. Each action's row ID is saved in its request,
      so a second run never adds it twice, as with issue numbers. A dry
      run writes the changes into `sheet-changes.md` instead. An action
      with a crop has the crop uploaded to the Drive folder in
      `KAIKU_DRIVE_FOLDER_ID`, and its link put in the Screenshot column.
      An action without one leaves the column empty. The upload goes in
      `kaiku/sheet.py`, using the Drive API through the same service
      account.
- [x] Decided while building: the business handover runs whenever
      actions were raised or any are open, even with no trigger, so
      actions reported done without "Kaiku done" are still caught. A dry
      run that cannot reach the sheet reads no open actions rather than
      fail, so a test call works before the Google set-up. Drive takes a
      `multipart/related` upload, so the body is built by hand rather
      than with `requests`' form upload. An action's crop is checked and
      widened as a request's is.
- [x] Tests: a business meeting's issue triggers taking the dev path,
      the two handovers in order, the Drive upload with a fake client,
      `actions-open.json` from a fake sheet, the business prompt,
      the check rejecting an unknown ID or a quote not in the transcript,
      the publisher's appends and ticks, a second run adding nothing, an
      `unsure` tick leaving Status alone, and the dry run.

## Phase 11: Live business meetings

- [x] In live mode, hand each ready `action` trigger to Claude through
      the Phase 5 queue, with a "One action, during the meeting" section
      in `procedure-business.md`, then append its row to the sheet. Each
      `done` trigger goes the same way and ticks its row, with the quote.
      `issue` triggers in a business meeting already go live through
      Phase 5 unchanged.
- [x] Write `actions-open.json` once, when the join starts, so a live
      "Kaiku done" can only tick an action that was open before the
      meeting or was added live in it.
- [x] At the final pass, match each action and tick to a live one by
      speaker and a time within 5 seconds, as Phase 7 does for issues,
      keeping its row ID, so no row is added or ticked twice. Then
      Claude reviews the open actions against the whole transcript as
      Phase 10 does, and the publisher updates any live row the final
      pass rewrote.
- [x] Decided while building: the final pass matches by trigger kind as
      well as speaker and time. Each action keeps its `row_id` and what
      was `published`, and each applied tick is marked, so a rewrite by
      Claude is put back before checking. Ticks already applied are not
      checked again, because the action they ticked is no longer open.
      `kaiku check --business --live <n>` checks one live trigger.
- [x] Tests: a live action appended once, a live tick, a tick of an ID
      not open at the start rejected, the final pass matching live
      actions and ticks, and the review still ticking an action reported
      done without a trigger.

## Phase 12: The README

- [x] Add a "Live mode" section to `README.md`: what it does, the
      setting and the flags, the tuning settings, and that the final pass
      always runs afterwards.
- [x] Add a "Join the call" section too, because the README had none
      for `kaiku join` and the timer, and live mode builds on them.
- [x] Add a "Business meetings" section: the room, `just business` and `just business-stop`, the
      triggers, the sheet's columns, setting up the service account and
      `people.json`, and `kaiku sheet-check`.

## After the run

- [ ] **Mark holds a short bot test call** with
      `uv run kaiku join --dry-run`, to prove the after-the-event path
      end to end with the room password and the zoomed screenshot. Live
      mode builds on it, so it comes first.
- [ ] **Mark holds a live test call** with
      `uv run kaiku join --live --dry-run`, and the findings go here: how
      far behind Whisper fell, and how long after each trigger its draft
      appeared. Only then is `KAIKU_MODE=live` set in `.env`.
- [ ] **Mark sets up the Google side.** Create a Google Cloud project,
      turn on the Google Sheets API, and create a service account with a
      JSON key saved as `~/.config/kaiku/google-key.json`. Create the
      private sheet and share it with the service account's email as an
      editor. Put its ID, the part of the sheet's link between `/d/` and
      `/edit`, in `.env` as `KAIKU_SHEET_ID`. Then run
      `uv run kaiku sheet-check`.
- [ ] **Mark makes the Drive folder for screenshots.** Turn on the Google
      Drive API in the same project. Make a folder on a shared drive,
      because a service account has no Drive storage of its own, and add
      the service account to the shared drive as a content manager. Put
      the folder's ID in `.env` as `KAIKU_DRIVE_FOLDER_ID`.
- [ ] **Mark writes `~/.config/kaiku/people.json`**, mapping each
      person's name in the call to their name in the sheet.
- [ ] **Mark holds a business test call** with
      `uv run kaiku join --purpose business --dry-run`, and checks
      `sheet-changes.md` before the first real business meeting.

## Decisions

- **Live mode adds to the after-the-event run rather than replacing it**
  - the final pass is the same `kaiku process`, so both modes share
  their transcription, trigger finding, procedure and publishing.
  Switching `KAIKU_MODE` back to `after` is always a safe retreat.
- **Business and dev are a purpose, separate from live and after** -
  the purpose decides what Kaiku listens for and where results go, and
  the timing decides when. Business meetings reuse the recording,
  transcription, trigger finding and handover, and add only their own
  procedure and publisher.
- **The Google set-up comes after the run, not before it** - every test
  uses a fake sheet, so `/f` can build business mode without Google
  access, and the real sheet is checked by `kaiku sheet-check` once Mark
  has set it up.
- **The live pass only listens for "Kaiku issue"** - as after the
  meeting, Kaiku never guesses at a request from general conversation.
  Updates only extend a request someone already raised.
- **Live issues are opened during the call but only updated after it**
  - checking for more detail during the call would keep Claude busy for
  most of the meeting, and the final pass reads the whole transcript
  anyway, so it adds later detail better and edits each issue once.
- **Each live request is one Claude turn** - the handover clears the
  session each time, so each turn stays small and a slow one holds up
  only the queue behind it.
- **The final pass transcribes again rather than joining the chunks** -
  it costs time after the meeting, but the issues it tidies are then
  built from the best transcript.
