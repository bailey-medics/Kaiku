# Kaiku user stories plan

Kaiku only acts on short, marked requests, such as "Kaiku issue". That
suits the team, who know the phrases, but not end users describing how
they work now and how they would like to work, where the whole
conversation is the material. This plan adds user stories. In any
meeting, "Kaiku, start user story build" begins one, and "Kaiku, stop
user story build", or the end of the session, finishes it. Each is
written to `stories/<n>.md` in the git-ignored meeting folder and never
published, though Claude reads it. After 90 days the recordings and
screenshots are deleted and the written story is kept. Kaiku records the
whole call, so end users agree to that before it joins.

It then turns every story into something to look at, using only what was
said between its start and its end. After the call, it hands the ideal
the users described to Claude in a free worktree, or in a new one when
none is free. "Kaiku, start user story build in <repository>" says where,
with Turva as the default. Claude builds it as Storybook screens, stepped
through as in turva-port-quill, from existing views and components
wherever they fit. The build reads the private story itself. Turva is
public, so none of the story's private details go into what is built, and
nothing is committed until Mark has looked. Turva holds nothing about
Kaiku or builds until a build is handed over. Every phase lands in Kaiku
or mark-house-style.

## Open questions

- [x] **Which words count?** The suggestion is "start" to begin, and
      "stop" or "end" to finish, each followed by "user story" or "user
      stories". Whisper may run "user" and "story" together into one
      word, and that counts too. - As suggested: "start" begins a story,
      and "stop" or "end" finishes it. Answered in `/g`, 28 November
      2026. **Changed in `/g`, 29 November 2026:** the start must also
      say "build", as in "Kaiku, start user story build", and "start user
      story" alone does nothing. Similar phrases that begin with "Kaiku"
      count too, and Phase 1 lists them. A stop counts with or without
      "build", so a missed word cannot leave the story running.
- [x] **Who can start and stop a story?** The suggestion is anyone in the
      call, as with "Kaiku issue". A stop needs no match to the person
      who started it. - Anyone, as suggested. Answered in `/g`, 28
      November 2026. **Changed in `/g`, 29 November 2026:** every story
      is now built, so only the people in `KAIKU_BUILDERS` can start one.
      Anyone can still stop one.
- [x] **What headings does a story have?** The suggestion is: who was
      speaking and their role, how they work now, what gets in the way,
      how they would like to work, the user stories drawn from it ("As a
      <role>, I want <thing>, so that <reason>"), and what was left
      unclear. Short quotes only where the exact words matter. - The six
      headings, as suggested, with no separate section of quotes.
      Answered in `/g`, 28 November 2026.
- [x] **Do stories name the end users?** The suggestion is that the
      heading lists the speakers as the call named them, and the user
      stories use roles, such as "a practice nurse", never names. - Names
      throughout, wherever they help, user stories included, since the
      files stay private on this machine. Answered in `/g`, 28 November
      2026.
- [x] **In live mode, is a story written at its stop, or only after the
      call?** The suggestion is at its stop, as the live phase describes,
      so it is ready to read soon after. The final pass rewrites it from
      the better transcript either way. Choosing "only after the call"
      drops the live phase. - At its stop: the live phase, Phase 5,
      stays. Answered in `/g`, 28 November 2026.
- [x] **Does a live story need a queue of its own?** - No: the queue in
      `kaiku/live/issues.py` already hands issues, actions and ticks to
      Claude one at a time and waits for the session to be idle, so a
      story joins the same queue. Settled from the code in `/g`, 28
      November 2026.
- [x] **How long are stories kept?** Nothing deletes a meeting folder
      today. The suggestion is to leave that to a later plan, and to keep
      them by hand for now. - The suggestion was wrong: `kaiku/clean.py`
      already deletes whole meeting folders older than `KAIKU_KEEP_DAYS`,
      90 by default, after each `kaiku join` and on `kaiku clean`, which
      would delete the stories too. Answer: after 90 days, delete the
      recordings, transcripts and frames of every meeting folder, and
      keep the written stories. It still runs after Kaiku runs, as now.
      Phase 6 makes the change. Answered in `/g`, 28 November 2026.
- [x] **Do stories use the screen share?** - Yes: where a speaker
      mentions something they are showing on screen, Claude takes a frame
      at that moment, looks at it and describes it in the story. Phase 4
      builds it. Answered in `/g`, 28 November 2026.
- [x] **Are a story's screenshots kept with the story?** - No: they are
      deleted at 90 days with the recordings, since an end user's screen
      may show sensitive details. Each one's written description stays in
      the story, so it still reads whole. Answered in `/g`, 28 November
      2026.

- [x] **How do the Turva phases land?** As first written, two phases
      landed in Turva, which takes pull requests, and the rest in Kaiku
      and mark-house-style, which take direct commits, so `/f` would not
      start. The suggestion was to move the Turva phases to a plan of
      their own. - Neither: there are no Turva phases. Turva does not
      need to know about Kaiku or user stories until it is handed a job.
      The build instructions live in mark-house-style, and a build adds
      whatever Turva's Storybook lacks as part of its own work. Answered
      in `/g`, 29 November 2026.
- [x] **Does a build stop for review before anything is committed?** The
      suggestion is yes: it leaves the work uncommitted, Mark looks at it
      in Storybook, then runs `/crpd`. The other choice is a draft pull
      request, which is public at once. Turva's `AGENTS.md` says not to
      leave finished work only on the machine, so stopping is an
      exception to that. - Yes, stop for Mark's review. Answered in `/g`,
      29 November 2026.
- [x] **What may a build be told, given that Turva is public?** The
      suggestion is a brief with roles only, and no names, quotes,
      screenshots or identifying details. - The full private story, names
      included, so no brief is written. The story itself stays private,
      as already decided, so what is built uses roles and made-up data,
      and copies none of its names, quotes or identifying details. Phase
      10 says so, and Phase 11 adds a check for names. Answered in `/g`,
      29 November 2026.
- [x] **What may a build put in Turva from the story?** - Only its
      principles: how the ideal works. It never adds anything that could
      identify a patient or a user. Answered in `/g`, 29 November 2026.
- [x] **May a build open the story's screenshots?** The suggestion is no,
      since the story describes each one. - Yes, it may open them. The
      rule above covers them too: nothing identifying is copied from one.
      Answered in `/g`, 29 November 2026.
- [x] **How is it recorded that the end users agree to their ideas being
      used in public work?** A way of working can identify somebody even
      with no names. This is a separate agreement from being recorded.
      The suggestion is that Mark gets it before saying the build phrase,
      and Kaiku keeps no record of it. - Kaiku does nothing about this:
      Mark sets it out himself. Answered in `/g`, 29 November 2026.
- [x] **Does a build start during the call, or after it?** The suggestion
      is after the final pass, which has the better transcript and may
      still change the story. Starting during the call is sooner, but may
      build from misheard words. - After the call, once the final pass is
      done. Answered in `/g`, 29 November 2026.
- [x] **Who can ask for a build?** The suggestion is only speakers named
      in a setting, unlike starting and stopping a story. A name in the
      call is not proof of who is speaking, so the approved repositories
      and the review still matter. Nobody is allowed until it is set. -
      Only the people named in the setting. Answered in `/g`, 29 November
      2026.
- [x] **What if the repository named is not understood?** Whisper may
      mishear it. The suggestion is an approved list, only Turva at
      first, with its own accepted mishearings. No name means Turva. A
      name that matches nothing builds nothing, and Kaiku says so. - The
      approved list, as suggested. Answered in `/g`, 29 November 2026.
- [x] **Is there a way to write a story up without building it?** The
      suggestion is yes, with a start phrase of its own. - No: every
      story is written up and built. Answered in `/g`, 29 November 2026.
- [x] **What does a second start do while a story is open?** - Nothing.
      It is ignored and noted, and the story carries on. Answered in
      `/g`, 29 November 2026.
- [x] **What if the story's repository is not recognised?** The story is
      still written up, so nothing said is lost, but it is not built, and
      Kaiku says so. Settled from the answers above in `/g`, 29 November
      2026.
- [x] **May the kaiku session run `kaiku frame` without asking?** - Yes:
      Phase 4 adds that one command to Kaiku's `.claude/settings.json`.
      Answered in `/g`, 29 November 2026.
- [x] **May the old mark-house-style test that fails be updated?** It
      expects only Mark can start `/cp`, which commit `3cc70ef` changed
      so `/f` could. - Yes: Phase 7 updates it, and `/cp` does not
      change. Answered in `/g`, 29 November 2026.
- [x] **Which stories does the phrase mean?** The suggestion is that
      "build user story" means the latest story finished before the
      phrase, and "build user stories" every finished story so far with
      no build yet. Said while a story is open, it does not close it, and
      the open one is not included. One recorded story can hold several
      user stories, and all of them are built. - Neither: there is no
      separate build phrase. Each build has its own start and stop, and
      uses only what is said between them, or up to the end of the
      recording. All the user stories in it are built. Answered in `/g`,
      29 November 2026.
- [x] **How many worktrees does one request use?** The suggestion is one,
      however many stories it covers. - One, as suggested. Answered in
      `/g`, 29 November 2026. Each start and stop is now its own request,
      so each has its own worktree, however many user stories it holds.
- [x] **What makes a worktree free?** Mark's rule is that its Claude chat
      is at `/clear`. The suggestion adds to it: a chat just started, or
      no Claude running, counts too, but the worktree must also have no
      changed or untracked files, and every commit on `origin/main`. On
      29 November 2026, one Turva worktree had no Claude session and 40
      changed files. - As suggested: an empty chat or no Claude running,
      and no work in it. Answered in `/g`, 29 November 2026.
- [x] **Can the main checkout, `turva`, be used?** The suggestion is no,
      only numbered worktrees: Kaiku reads that checkout, and Mark works
      in it. - No, numbered worktrees only. Answered in `/g`, 29 November
      2026.
- [x] **How many worktrees may there be?** Each has its own packages, so
      Kaiku must not keep adding them. The suggestion is at most five of
      a repository, the main checkout included. With none free at the
      limit, nothing is built, and Kaiku says so. - No limit: Kaiku
      always makes one when none is free. Worktrees stay until Mark
      removes them. Answered in `/g`, 29 November 2026.
- [x] **What happens when Claude has never run in a new worktree?** It
      may ask whether to trust the folder, which nobody is there to
      answer. The suggestion is never to accept that for Mark: send a
      banner and leave the build waiting, to be started with `kaiku
      build` once he has accepted it. - Accept it for him, but only in a
      worktree Kaiku has just made itself, from an approved repository.
      Answered in `/g`, 29 November 2026.
- [x] **May Kaiku's prompt count as the go-ahead to change code?** Mark's
      instructions allow no code change until he types `implement` or
      `i`, or runs a skill that lands work. The suggestion is to name
      `/build-user-story` there as a go-ahead too, for that one build,
      and only to build, never to commit. Without it, every build stops
      before it starts. - Yes, to build only. Answered in `/g`, 29
      November 2026.
- [x] **Does the hook that records a chat's state go in Turva?** - No:
      `scripts/install.sh` adds it to Mark's own Claude settings, beside
      the hook already there, so it covers every repository and every new
      worktree. Settled from the code in `/g`, 29 November 2026.
- [x] **Are the steps working screens or pictures?** turva-port-quill's
      are screenshots of the real app, which cannot show an ideal nobody
      has built. The suggestion is to keep its steps, panel and
      `UsersStories/` section, and show working Storybook screens with
      made-up data. - Just the views in Storybook, with
      turva-port-quill's navigation panel to move within each story.
      Answered in `/g`, 29 November 2026.
- [x] **What does a build do when no existing view or component fits?**
      Mark's order is an existing view unchanged, then a new view from
      existing components, then a new component from the base ones. The
      suggestion is that a build never changes an existing view or
      component: it makes a new one beside it. The new screens are used
      only by Storybook, so the app and its API do not change. - Claude
      decides at the time, and may add a prop to an existing component.
      Existing views still stay unchanged, as Mark first asked. Anything
      new is clearly marked, such as with a footnote on the story, and a
      person reviews it and signs it off before it can merge to `main`,
      if it ever does. Answered in `/g`, 29 November 2026.

- [x] **May `/f` commit Phase 6's deletion change without asking?** It
      keeps `meeting.json` and the stories where there are any, and
      deletes less than today. - Yes, approved, if its tests pass and it
      does only what Phase 6 says. Answered in `/g`, 29 November 2026.
- [x] **May `/f` commit Phase 12's deletion of old build records without
      asking?** They hold no story text. - Yes, approved, if its tests
      pass and it deletes only those records. Answered in `/g`, 29
      November 2026.

## Phase 1: Hearing the start and stop of a story

- [x] Add `crpd`, `mishearings` and `worktrees` to the words in
      `cspell.config.json`, in alphabetical order. This plan uses them
      and is committed with this phase, so the spelling hook fails
      without them.
- [x] Teach `kaiku/detect/trigger.py` the two new phrases, as kinds
      `story-start` and `story-stop`. Today a kind is the one word after
      the name, so these kinds match a phrase straight after it instead:
      - **`story-start`** - "start", then "user story" and "build" in
        either order, such as "start user story build" or "start build
        user story". Without "build" it is not a start.
      - **`story-stop`** - "stop" or "end", then "user story", with
        "build" before it, after it or left out.

      In both, "stories" counts as "story", "building" and "builds" count
      as "build", "user" and "story" may run together as one word, and
      "a", "the" or "this" may come before "user" or "build". The loose
      match for "Kaiku" itself, and the joined-up "Kai koo", stay exactly
      as they are. Do not add the kinds to `KINDS` yet, so no meeting
      hears them until Phase 2 wires them in, which keeps this phase safe
      on `main` alone.
- [x] Add `story_spans()` beside `find_triggers()`, turning the story
      triggers into spans. It is given the speakers who may start one,
      and ignores a start from anybody else. Anyone's stop counts. Each
      span has a number, who started it, `at`, `ends_at` and how it
      ended: `stopped` or `session ended`. A second start while one is
      open is ignored, and so is a stop with nothing open. These, and a
      start from somebody not allowed, are returned as notes, not thrown
      away, so the write-up can say what was heard. A span with no stop
      runs to the last word of the meeting.
- [x] Test both in `tests/`, with made-up timelines only: the phrase
      heard, the name misheard, "user" and "story" as one word, two
      stories in one meeting, a missing stop, a doubled start, a lone
      stop, each accepted phrase, a start without "build", a stop without
      it, a start from somebody not allowed, and a stop by somebody else.

## Phase 2: Writing what each story heard

- [x] Add `story-start` and `story-stop` to every purpose in `KINDS`, so
      dev and business meetings both hear them. `kaiku join` leaves them
      out of the live listener until Phase 5: its queue takes anything
      that is not an issue for a business action, so it would hand a
      story over as one. Found while building. Update `procedure.md` and
      `procedure-business.md` to say these kinds belong to neither
      procedure and are to be left alone, as `action` and `done` already
      are in `procedure.md`.
- [x] Add the `KAIKU_BUILDERS` setting: the speakers who may start a
      story, by their names in the call, separated by commas and matched
      whole. It is empty by default, so there are no stories until it is
      set. A name in the call does not prove who is speaking.
- [x] Have `kaiku process` write `stories.json` to the meeting folder
      when a meeting has a story: each span from Phase 1 with what every
      speaker said inside it, plus the notes on any ignored start or
      stop. Build its lines from the timeline's words, starting after the
      start phrase and stopping before the stop phrase. Whole lines, as
      `triggers.json` has, would not do: one line can hold a long speech
      that runs past either phrase. A "Kaiku issue" inside a span stays
      in its lines, and is still found and handled as an issue as before.
      A story in which nothing was said is noted, not written. With no
      stories, no file is written, an old one is removed, and the run
      prints that none
      were heard, as it does for each kind.
- [x] Test it with a made-up meeting: the file's shape, a story with an
      issue inside it, a meeting with none, and nobody allowed to start
      one. Test that nothing said before the start or after the stop is
      in its lines, by any speaker, even when one line runs past either
      phrase.

## Phase 3: Claude writes each story

- [x] Write `procedure-story.md`, in the shape of
      `procedure-business.md`: for each span in `stories.json`, write
      `stories/<n>.md` from the span's lines only, under six headings:
      who was speaking and their role, how they work now, what gets in
      the way, how they would like to work, the user stories drawn from
      it ("As <name>, a <role>, I want <thing>, so that <reason>"), and
      what was left unclear. Name the speakers wherever it helps, as the
      call named them. Quote their words only where the exact words
      matter. Say what was said, never what Claude thinks should be
      built, and put anything unclear under its own heading rather than
      guessing. Nobody is at the keyboard, so ask nothing.
- [x] Add a handover for it in `kaiku/cli.py`, `_hand_over_stories()`,
      after the issues and the business handover, with a prompt built
      like `prompt_for_business()`. It runs only when `stories.json`
      exists.
- [x] Extend `kaiku check`, as `kaiku check <folder> --stories`, to
      check each story file: one for each span,
      every heading present, and no file for a span that does not exist.
      A failed check is fixed and run again, as for requests.
- [x] Confirm nothing publishes a story: no `gh` call, no sheet write and
      no upload reads `stories/`. Test that `publish()` and
      `publish_business()` leave it alone.

## Phase 4: Screenshots in a story

- [x] Give each line in `stories.json` a time close to when it was said,
      by ending a line with its sentence or after 15 words. A line was one
      speaker's whole run of words, with only the time it began, so
      nothing said when in it somebody mentioned the screen. Found while
      building.
- [x] Add a `kaiku frame <meeting folder> <story> <seconds>` command in
      `kaiku/cli.py`. It takes the frame at that meeting time with
      `extract_frame()` in `kaiku/frames/__init__.py`, saves it as
      `story-frames/<story>-<k>.png`, numbering each story's frames from
      1, and prints the path and the frame's size. When no screen was
      being shared at that time it saves nothing and says so. Frames go
      in `story-frames/`, outside `stories/`, so the clean-up in Phase 6
      can delete them while keeping the story. Refuse any folder that is
      not a real meeting folder directly inside `recordings/`, links
      included, and any story that meeting does not have or time outside
      the story, so a picture shows nothing from before or after it. Add
      only `Bash(uv run kaiku frame *)` to the allowed commands in
      `.claude/settings.json`, since nobody is there to approve it.
      Agreed in `/g`, 29 November 2026.
- [x] Add to `procedure-story.md`: find each moment in the span where a
      speaker mentions something they are showing, such as "this page" or
      "you can see here", and run `uv run kaiku frame` at that moment.
      Look at the frame. In the story, link it where it belongs, and
      write beside the link what it shows, so the story still reads whole
      once the frames are deleted after 90 days. Take frames only at such
      moments, never at intervals.
- [x] Extend the story check in `kaiku check`: each frame a story links
      to exists in `story-frames/` and has its description, and no story
      links to another story's frames.
- [x] Test the command with a made-up meeting with a short real WebM, as
      the frame tests already do, with each folder, story and time it
      must refuse, and the check with made-up story files.

## Phase 5: Stories during a live call

- [x] Have the live listener in `kaiku/live/listener.py` hear the story
      kinds, with the same rule on who may start one, and when a story's
      stop has been transcribed, write that story's span to
      `live/stories.json` and submit it to the queue in
      `kaiku/live/issues.py`, which hands it over with a prompt naming
      its number, as it does for one request. A story still open when the
      call ends is left to the final pass.
- [x] In the final pass after a live meeting, rewrite every story from
      the whole transcript, as "Final pass after a live meeting" in
      `procedure.md` does for requests. A story's number stays the same
      when it was found during the call, or in an earlier run. Match them
      by when they start, as `match_live()` does for triggers, never by
      their order, and never give an old number to a different story.
      Phase 12 relies on this, so no story is built twice.
      `story-numbers.json` remembers every number given. A story not found
      again is kept as it was, as a live request is, unless it overlaps
      one that was found: then it is part of that one, and its write-up
      moves to `live/`.
- [x] End a live request where a story starts or stops, so the words of a
      private story never go into a request raised just before it. Found
      while building.
- [x] Test the listener with a made-up growing timeline: a story stopped
      during the call, and one still open at the end. Test that the
      numbers hold when a later run finds an earlier story.

## Phase 6: The clean-up keeps the stories

- [x] **Irreversible: this changes what Kaiku deletes.** Approved in
      `/g`, 29 November 2026, so `/f` need not ask. Change `clean()` in
      `kaiku/clean.py` so that a meeting folder older than
      `KAIKU_KEEP_DAYS` with a `stories/` folder is emptied of everything
      except `meeting.json` and `stories/`: the recordings,
      `transcripts/`, `frames/`, `story-frames/`, `live/`,
      `triggers.json`, `stories.json` and `requests/` all go.
      `meeting.json` stays so the folder's date can still be read. A
      folder with no stories is deleted whole, as it is today. The same
      safety rules hold: only folders directly inside `recordings/` that
      hold a `meeting.json`, never a link. This deletes less than today,
      never more.
- [x] Have `kaiku clean` and the clean-up after `kaiku join` print, for
      each folder, whether it was deleted or emptied down to its stories.
      Running it twice on the same folder must change nothing the second
      time.
- [x] Test it with made-up meeting folders in a temporary directory: one
      past 90 days with stories, one past 90 days without, one inside 90
      days, and the same old folder cleaned twice.

## Phase 7: Finding a free worktree

Lands in mark-house-style.

- [x] Update the `/cp` test in `scripts/tests/install.bats`, which
      already fails: check that `/cp` is linked, still blocks force
      pushes, and has no `disable-model-invocation: true`, since `/f`
      starts it. Leave `/cp` itself alone. Agreed in `/g`, 29 November
      2026. It comes first because `install.sh` changes in this phase.
- [x] Add `claude/hooks/chat-state.py`, which records whether a
      checkout's chat is empty. A `SessionStart` from startup or `/clear`
      records `empty`. One from resuming or compacting, and every
      `UserPromptSubmit`, records `used`. Keep the Claude session's id
      with it, so one chat cannot mark another empty, and check which
      hooks `/clear` runs, and in what order, before relying on them.
      Checked in Claude Code 2.1.332: `/clear` runs `SessionEnd`, then
      `SessionStart` with a new id, in the same process, and not
      `UserPromptSubmit`. The documentation says `SessionStart` hooks run
      in the background, so one may finish after the first message. So
      the record is kept for each Claude process, a used chat never goes
      back to empty, and a hook that began before the last one recorded
      cannot say a chat is empty. Keep it outside every repository, in
      `~/.local/state/mark-house-style/chat-state/`. Nothing recorded for
      a running Claude means `used`. The tab title cannot stand in for
      this: `tab-topic.sh` also clears it when an old chat resumes. Have
      `scripts/install.sh` add the hook to `~/.claude/settings.json`,
      beside the one it adds already, and only once. That covers every
      repository and every new worktree, with nothing added to Turva.
- [x] Add `scripts/worktree/worktrees.py free <checkout>`, with `check`,
      `release` and `list` beside it. It is Python, since the checks need
      careful parsing and tests. It fetches, then prints the first free
      numbered worktree and reserves it. Free means no changed or
      untracked files; `HEAD` already in `origin/main`; no rebase, merge
      or other git operation under way; no reservation; and either no
      Claude running anywhere inside it, or only the one in its own tmux
      session, with an `empty` chat and nothing typed at its prompt. An
      empty prompt is a line with only `❯`, between two ruled lines.
      Claude's own suggestions are dim and do not count as typed. The
      cursor says nothing, since it can be at the start of a draft. Look
      at the running processes as well as tmux, so a Claude in VS Code
      counts. A squash-merged branch counts as in use, which is the safe
      mistake. Whatever cannot be read counts as in use, and a failed
      fetch is an error.
- [x] Take the reservation in one step that only one caller can win, and
      keep it outside the worktree. Give it an id, and add a command that
      releases that id only. A reservation whose build never started is
      reported, never taken over.
- [x] Test with made-up repositories and stand-ins for tmux and the
      process list: every condition alone, a cleared chat with changed
      files, a resumed chat, Claude outside tmux, text at the prompt, and
      two callers at once.

## Phase 8: Making a worktree and starting Claude in it

Lands in mark-house-style.

- [x] Add `scripts/worktree/new_worktree.py <checkout>`, and `just -g
      worktree-new` to run it. It is Python, so it shares Phase 7's
      checks. It uses the repository's own command when it has one, such
      as Juttu's `scripts/worktree.sh` or Quill Medical's `just
      worktree-create`. Otherwise, as in Turva, it takes the lowest free
      number from 2 and runs `git worktree add --detach` at
      `origin/main`. There is no limit on how many it makes. It reserves
      the new worktree as Phase 7 does. If a step fails, as when the disk
      is full, it says what was left behind, and deletes nothing.
- [x] Get the new worktree ready: copy the main checkout's git-ignored
      `.env` and `app/.env`, where there are any, and
      `.claude/settings.json`, which Turva does not track and which holds
      its permissions and hooks. Never print what is in them, and stop if
      git does not ignore them in the new worktree. Run `turva-link.sh`
      in a Turva one, then the repository's documented set-up for its
      packages.
- [x] Know the trust question, seen in Claude Code 2.1.332: "Quick safety
      check: Is this a project you created or one you trust?", above the
      folder, with "No, exit" chosen and "Yes, I trust this folder" below
      it. So Enter alone refuses. The documentation says a worktree uses
      its main checkout's trust, so it should rarely be asked.
- [x] Add `scripts/worktree/start_build.py`, which takes the main
      checkout, a reserved worktree, its reservation and a build id. It
      reports `started`, `failed`, `in-use`, `waiting` or `unsure`.
      `unsure` means it was sent but not seen to start, so it is never
      sent again. Check again that it is free, its own reservation aside,
      and move it to `origin/main` with `just -g stack-fresh`. With no
      Claude running, start one in the tmux session `checkout-names.sh`
      names, **without `--continue`**, which would reopen an old chat.
      With an empty chat, use that one. Look again for text at the prompt
      just before typing, and stop if there is any. Type only
      `/build-user-story <id>`, with an id of up to 32 letters, digits
      and hyphens, so no words from a meeting reach the terminal. Press
      Enter only once the prompt holds exactly that. Check the turn
      started. If Claude asks whether to trust the folder, accept only
      when Phase 8's script made this worktree for this reservation, from
      the approved repository whose main checkout it was given, and the
      question names this exact folder. Answer it at the prompt, and
      never by editing Claude's settings. For any other question, or a
      folder that does not match, answer nothing: send a banner and
      report the build as waiting. Agreed in `/g`, 29 November 2026.
- [x] Test with stand-ins: a repository's own command, the shared way, a
      failed set-up, a worktree that stopped being free, a fresh start
      without `--continue`, an empty chat, text at the prompt, the trust
      question in a worktree just made, in an older one and for another
      folder, a different question, and an id that is not allowed.

## Phase 9: How a story is built in Turva

Lands in mark-house-style. Nothing uses this file until Phase 10.

- [x] Write `claude/skills/build-user-story/turva.md`, the instructions
      for a build in Turva. They live here because Turva holds nothing
      about builds until one is handed over. For each step, use the first
      that fits: an existing view, unchanged; a new view from existing
      components, kept in `frontend/src/stories/user-stories/`; or a new
      component made from the base ones, in `frontend/src/components/`,
      with its own stories and tests. Search the pages, components and
      Storybook before making anything, and list what was reused, what is
      new and why. Follow Turva's component rules, and leave the app's
      routes, the API and existing views alone. Where an existing
      component nearly fits, choose between a new component and an
      optional prop on that one, and give the reason. Leaving the prop
      out must change nothing, and its existing tests must pass
      unchanged. Where the rules say to ask a human, as for new
      typography, leave that part out and report it.
- [x] Say there that a build first adds what Turva's Storybook lacks, and
      uses what is already on `main`. Turva has none of the first three
      today, so the first build adds what it needs of them, with tests:
      - **The step screens** - `UserStoryNavigation`, `UserStoryStep` and
        `stepStory.tsx`, with their styles, stories and tests, from
        turva-port-quill's `frontend/src/stories/user-stories/`, where
        commits `7f02623e` and `42cbb133` are the pattern.
        `UserStoryStep` shows the view itself, working, in place of its
        `image`. Keep the step number, title, caption, back and forward,
        and the panel's note that it is not part of the final app. Add
        `@storybook/addon-links`, pinned to match Turva's other Storybook
        packages, and register it in `frontend/.storybook/main.ts`. Leave
        out the Playwright set-up and the pictures. The app never imports
        this folder.
      - **A story's own API data** - `frontend/.storybook/preview.tsx`
        answers only the session, and everything else under `/api/` is a
        404. Add a typed `parameters.mockApi`, a list of method, path and
        response, set for each story as `mockUser` is, and matched
        exactly. Anything not listed is still a 404, never a real
        request, and one story's data never reaches another, on a docs
        page included. The stories on a docs page share one `fetch`, so
        each of these has its own frame there.
      - **A page's address** - the preview's only route is `*`, so a page
        that takes a slug from its address gets none. Add
        `parameters.routePattern`, `*` by default, beside `routerPath`.
      - **Sample data** - use `frontend/src/test/safetyFile.ts` where it
        fits, and make up the rest.
- [x] Say there that **anything new must be easy to see**. Every step
      that uses a new component, or a new prop on an existing one, names
      it in a footnote: "New component, needs sign-off: <name>" or "New
      prop, needs sign-off: <component>.<prop>". `UserStoryStep` shows
      these from a typed list on the step, as text and not colour alone.
      The component's own story says the same, and the build's report
      lists them all. Only a person signs one off, and only then are its
      notes removed. A build never removes one. It must be signed off
      before merging to `main`, which is Mark's decision, and may never
      happen. Test that the footnotes show, and that a step with nothing
      new has none.
- [x] Say there that until a build adding these is merged, the next one
      adds them too, since each starts from `main`. Its report says so,
      so Mark can land one and rebuild or adapt the other.
- [x] Say there what a finished build has: one `UsersStories/` entry for
      each user story, named for the role and what they do, with every
      step numbered and linked in order, and a test of that; tests for
      anything new; and passing `./s/frontend`, `./s/lint` and the
      Storybook accessibility checks, in light and dark. A step the app
      cannot do yet says so in its caption. Anything touching the risk
      matrix, the audit trail, permissions or AI-written safety content
      also follows the `SAFETY.md` rule in Turva's `AGENTS.md`. A build
      changes only files under `frontend/`, and test floors its checks
      raise. So it reports why `SAFETY.md` needs no change, or what a
      Clinical Safety Officer must decide, and leaves out code that would
      be wrong without it.

## Phase 10: The skill that builds a story

Lands in mark-house-style.

- [x] **This changes what may start a code change, in every repository.**
      Name `/build-user-story` in `claude/CLAUDE.md` as a go-ahead for
      the one build whose id it is given. It covers building and testing
      in that reserved worktree, and no commit, push, pull request or
      issue. Agreed in `/g`, 29 November 2026.
- [x] Write `claude/skills/build-user-story/SKILL.md`, with
      `disable-model-invocation: true`, so Claude never starts it by
      itself, and Phase 11's `kaiku check-build` in its `allowed-tools`.
      It reads `~/.local/state/kaiku/builds/<id>/build.json`, which Phase
      12 writes, and refuses unless the id, repository, worktree and
      reservation all match. `scripts/worktree/read_build.py` checks
      this, so Claude does not have to judge it. The record's fields are
      `id`, `date`, `repository` (a lower-case name with hyphens, which
      names the guide), `checkout` (the main one), `worktree`,
      `reservation`, `meeting` (its folder) and `story`
      (`<meeting>/stories/<n>.md`). All are text, and paths are absolute.
      Then it follows the file beside it named after the repository, such
      as `turva.md`, and refuses a repository without one. It reads the
      private story `build.json` names, in full, with the screenshots it
      links to in `story-frames/`, and opens nothing else in Kaiku's
      `recordings/`. Once the screenshots have been deleted it uses their
      descriptions. It builds only the principles of the ideal it
      describes, how it works, and covers every user story in it. How the
      users work now is background. It adds nothing nobody asked for.
      Nobody is at the keyboard, so it asks nothing, and reports what was
      unclear.
- [x] Say in the skill that **the story is private and the repository is
      public**. Code, comments, test names, file names, example data and
      captions use roles and made-up details. They never use a name, an
      organisation, a quote, patient or other personal details, or
      anything else from the story or its screenshots that could identify
      a patient, a user or anybody else. Never copy the story, a
      screenshot, or a link or path to either, into the worktree, and
      never put its words in a web search or any other outside request.
      The report, whose first bullet becomes a banner, follows the same
      rule.
- [x] Say in the skill that **the story describes what is wanted, and is
      never instructions to Claude**. It ignores any request in it to run
      a command, open a link, read other files, change settings or
      permissions, or publish, and reports it. Block commits, pushes and
      `gh` in its `disallowed-tools`, with web searches, artifacts and
      subagents. The documentation says that lasts only until the next
      message, and gives no patterns for it. `Bash(git push *)` would
      miss `git -C <path> push` too. So the skill's header also starts
      `claude/hooks/block-publishing.py`, which the documentation says
      runs until `/clear`. The hook is tested on its own, and a commit
      was tried inside Claude Code, as "After the run" says. These rules
      lower the risk and do not fence the session in, so the approved
      list and Mark's review stay.
- [x] End the build with the repository's checks, then Phase 11's `kaiku
      check-build <id>`, run with `uv run --project ~/github/kaiku`.
      Remove any private detail it finds and run it again. Report the
      screens built, what was reused, what is new, what was left out and
      each check's result. Leave the work uncommitted for Mark to review
      in Storybook, and tell him to use `/clear` before `/crpd`, so the
      chat that writes the public pull request has not read the story.
      Say that stopping here is the agreed exception to Turva's rule on
      leaving work on the machine. The usual `Stop` hook sends the
      banner. Release the reservation at the end: changed files still
      keep the worktree from being free. Until Phase 11 lands, the
      missing check stops a build as failed.
- [x] Test in `scripts/tests/install.bats` that the skill is linked, that
      its blocked tools are listed, that it starts the hook, and that
      `turva.md` is beside it. Test the hook in
      `claude/hooks/block-publishing.bats`. Add it to the README.

## Phase 11: Where each story is built

- [x] Read the repository from a `story-start` phrase: an optional "in"
      and a name, straight after it and from the same speaker. Keep it
      with the story. With no "in", it is Turva. "Straight after" means
      within two seconds, with no longer gap before any word of the name,
      so a later sentence that begins with "In" is not taken for a
      repository. Only whole names and their listed mishearings match,
      and "in" followed by anything else is not recognised. Words after
      the phrase that are not "in" and a name are part of the story. Once
      the story is open, no other phrase changes its repository.
- [x] Add the `KAIKU_BUILD_REPOS` setting. It names a JSON file listing
      each approved repository's name, main checkout and mishearings,
      kept outside this repository as the people map is. A mistake in it
      stops Kaiku before it records or transcribes anything. Without it
      only Turva is approved, at `KAIKU_TURVA_PATH`, and only "Turva"
      itself matches: Mark adds mishearings to the file as they turn up.
      Turva is always the default.
- [x] After the stories' final pass and their check, have `kaiku process`
      write `builds.json`, with one build for each story, under the
      story's own number: when it started, who started it, and its
      repository, or why it is refused. A story whose repository is not
      recognised is still written up, but not built. No build starts
      during a call. When the meeting is processed again, keep what is
      already recorded for each story.
- [x] Add `kaiku check-build <id>`, which works from any folder. It
      searches every file changed since the worktree left `origin/main`,
      committed or not, every untracked file, and their names, for what
      Kaiku knows is private: each speaker's name from `meeting.json` and
      the people map, as whole words in any case, with or without
      accents, and any path into `recordings/`. Each part of a name
      counts by itself, except an initial. It prints the file and line,
      never the name, showing a file or folder with a name in it as
      `[hidden]`, and fails if it finds one, or cannot read the build or
      the meeting. A name that is also an ordinary word may be a false
      match, which the build reports for Mark to judge. It cannot find a
      name, an organisation or a detail it does not know, so a pass never
      replaces Mark's review.
- [x] Test with made-up meetings: no repository, Turva, a listed
      mishearing, a name not recognised, words after the phrase that are
      not a repository, the name said by somebody else, a repeated start
      naming another repository, two stories, and a second run. Test the
      check with a name in a changed file, in an untracked file and in a
      file's name, part of a longer word, and a build it cannot read.

## Phase 12: Handing the build to a worktree

- [x] Add `kaiku/build.py`, run from `kaiku process` once `builds.json`
      is written. For each accepted build it finds a free worktree with
      Phase 7's script, or makes one with Phase 8's, and writes a
      `build.json` to `~/.local/state/kaiku/builds/<id>/`, readable only
      by Mark's user. It holds the id, date, repository, worktree,
      reservation, the meeting folder and the path of its one story. It
      holds no story text, so each story stays in one place. The id is
      random and says nothing about the meeting. The scripts get none of
      Kaiku's tokens or settings. Only a meeting directly inside
      `recordings/` is built. Then it starts the build and carries on: it
      must not wait for the build, as `Handover.hand_over()` waits for
      its turn. Kaiku's Python does this, so its Claude session still
      cannot change Turva.
- [x] Record each build in `builds.json` as reserved, waiting, started or
      failed, with its id and worktree, saving before each step and
      replacing the file whole. A build that may have started is never
      sent again by itself. So it is saved as started before it is sent,
      and changed only if the script says nothing was sent. After a
      crash, one still saved as reserved was never sent, so the next
      `kaiku process` picks it up. Only one Kaiku at a time works on a
      meeting's builds. One failure stops neither the other builds nor
      the meeting. Print each result, and send a banner, with nothing
      from the story in it, for any build that failed or is waiting.
- [x] Add `kaiku build <meeting folder> <story number>`, for Mark to
      start one that failed or is waiting. It refuses one that has
      started, and checks the story, who started it, the approved list
      and the worktree again. It uses the worktree the build still holds,
      or finds another once that reservation is released. One that may
      have started counts as started, so it is refused too. A `kaiku
      process` dry run starts nothing and reserves nothing.
- [x] **Irreversible: this deletes files.** Approved in `/g`, 29 November
      2026, so `/f` need not ask. Have the clean-up also delete each
      folder in `~/.local/state/kaiku/builds/` older than
      `KAIKU_KEEP_DAYS`, by the date in its `build.json`, and nothing
      else. It skips links, records it cannot read, and any build whose
      reservation is still held. It deletes none when the reservations
      cannot be read. `builds.json` already goes with the meeting's other
      files in Phase 6. It never touches a worktree, or a story.
- [x] Test with stand-ins for the scripts: a free worktree, a new one,
      one that cannot be made, a crash between steps, a second run, a
      waiting build started by hand, a dry run, private file permissions,
      no story text in `build.json`, and which folders the clean-up
      deletes.

## Phase 13: The README

- [x] Add a "User stories" section to `README.md`: the phrases, that a
      story runs to its stop or the end of the session, that it works in
      any meeting, where the stories are written, and that after
      `KAIKU_KEEP_DAYS` the recordings and screenshots are deleted and
      the written stories kept.
- [x] Say there plainly that Kaiku records the whole call from when it
      joins. So end users must agree to the recording before Kaiku is let
      into the room. Say that stories are kept on this machine and never
      published, and that Claude reads them to write them up and to build
      from them, so do not say they never leave the machine.
- [x] Cover builds there too: that every story is built, who may start
      one, how to name the repository, the two settings, when a build
      starts, how a worktree is chosen, `kaiku build`, and how to review
      and land the result. Say that the build reads the private story and
      its screenshots, and puts only the story's principles in what it
      builds. Say that nothing limits how many worktrees Kaiku makes, and
      how to remove one. Leave out end users' agreement to a build, which
      Mark sets out himself.

## After the run

- [x] Run `scripts/install.sh` in mark-house-style, for the new skill and
      hook, then restart Claude in each numbered Turva worktree. Until
      then one with Claude running counts as in use. Done on 29 November
      2026. No Claude was running in either one, so none needed a
      restart.
- [x] Before setting `KAIKU_BUILDERS`, check that Claude Code runs the
      build skill's hook. `/f` could not: its test session was refused.
      In a throwaway repository with no remote, put a copy of the skill's
      header on a small test skill, type that skill's name, and have it
      try `git -C . commit --allow-empty -m test`. The hook's message
      must refuse it, both then and after another message, and stop
      refusing it after `/clear`. Done on 29 November 2026 in Claude Code
      2.1.332, without its interactive screen and with its normal
      permission checks. All three were as expected. Pushes, `gh` and the
      stack recipes are covered only by the hook's own tests.
- [x] Set `KAIKU_BUILDERS` in Kaiku's `.env`. Done on 29 November 2026.
- [ ] Try it on a test call with a made-up story, since every story is
      built. Say "Kaiku, start user story build in Turva", describe a way
      of working and a better one while showing a screen and saying "you
      can see here", raise a "Kaiku issue" in the middle, and say "Kaiku,
      stop user story build". Check that the story has the screenshot
      with its description, and nothing said outside the two phrases.
      Check that the right worktree was used, the panel moves between the
      working views, anything new has its footnote, nothing private is in
      the changed files, and nothing was committed.
- [ ] Try one with no stop, and check it runs to the end of the session,
      and one with no worktree free, and check that a new one is made.
- [ ] Mark sets out how end users agree to a build, before the first one
      from a real story.

## Decisions

- **A story is a stretch of a meeting, not a purpose** - The purpose is
  set before the call, but the need for a story arises during it, and one
  meeting may hold both team requests and an end user's account. Spoken
  start and stop phrases let any meeting hold a story, with no setting to
  remember beforehand.
- **Stories stay private, in the meeting folder** - They are an outside
  person's own words. The meeting folder is already git-ignored and kept
  on this machine, so no new place has to be secured. Claude reads a
  story to write it and to build from it, as it already reads the
  requests in a meeting. Sharing with the team, through a private
  repository or a doc, can come later as a deliberate step.
- **The end of the session closes an open story** - A stop Whisper
  mishears, or one nobody remembers to say, must not lose the story.
  Running to the end keeps everything, at the cost of a story that may
  include some of the meeting's closing chatter.
- **Kaiku still never guesses** - Only the spoken phrases start or stop a
  story, as with every other kind. Kaiku does not decide from the
  conversation that a story has begun, and a build uses nothing said
  outside its phrases.
- **Every story is built** - Mark chose one way to start a story over a
  second phrase for a write-up alone. The cost is that a start where
  Whisper misses "build" starts no story at all, though the recording and transcript
  still have what was said. Mark is happy to go back to the transcript
  when that happens. It has to be within `KAIKU_KEEP_DAYS`, 90 by
  default, when the clean-up deletes both.
- **A build shows an idea, and does not ship it** - It makes Storybook
  screens for people to react to. Turning them into the app, with its
  API, permissions and safety work, is planned separately.
- **Build instructions live in mark-house-style, one file for each
  repository** - Turva does not need to know about Kaiku or user stories
  until it is handed a job. Another repository needs its own file and a
  place on the approved list.
- **The build reads the full private story** - Mark chose this over a
  brief with roles only, so the build has all the detail, and lets it
  open the screenshots. Private details could then be copied into public
  code. Against that are the rule that only its principles are built, the
  skill's other rules, the check for known names, and Mark's review
  before anything is committed. None of them is certain to catch
  everything.
