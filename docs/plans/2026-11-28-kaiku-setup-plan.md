# Kaiku setup plan

Kaiku is a new repository with nothing in it but a licence. Before any
product work starts, it needs to work like the other projects on the dev
box: the shared skills and `just` recipes from mark-house-style run in it,
`just cc` and `just tw` open its Claude and shell sessions in tmux, banners
and VS Code terminal tabs show its own icon, and its Claude session comes
back by itself after a reboot.

The outcome is a Kaiku checkout that the dev box treats as one of its own
projects, with a small TV icon that Kaiku keeps as its source and
mark-house-style copies for banners and tabs. Most of the work is in
mark-house-style, which names each project it knows about. Kaiku itself
gains a `justfile`, a `CLAUDE.md`, a cspell config, and the icon with
the script that renders it.

## Open questions

- [x] **Which colour do Kaiku's terminal rows take in the VS Code panel?**
      `PROJECT_COLOURS` in `vscode/checkout-name/terminals.js` gives each
      project one of VS Code's eight basic terminal colours, the nearest
      to its icon. The TV is teal, nearest `terminal.ansiCyan`, which
      Arnie already uses. Only `terminal.ansiBlack` is free, and white is
      for unknown folders. - None: the project colours are no longer
      used, so they are taken out of mark-house-style altogether, and
      Kaiku gets no colour. Answered in `/g`, 28 November 2026.
- [x] **Is the TV icon right as drafted?** The draft is the SVG in Phase
      1: a teal retro TV with two aerials and feet, on dark navy, in the
      style of Juttu's icon. - Yes, as drafted. Answered in `/g`,
      28 November 2026.
- [x] **Does Kaiku's Claude carry on its last conversation after a
      restart?** Every project does except Digest, whose nightly runs
      want a fresh one. - Yes, it carries on: `CONTINUE_CLAUDE` stays
      true. Answered in `/g`, 28 November 2026.
- [x] **Does Phase 2 go through a branch and pull request?** - No:
      mark-house-style's `CLAUDE.md` says it takes direct commits to
      `main`, and the repository's rule wins. Settled from the code in
      `/g`, 28 November 2026.
- [x] **How are mark-house-style's tmux and notification tests run?**
      Only `checkout-name-test` exists as a recipe; nothing runs
      `scripts/tmux/tests` or `scripts/notification/tests`. - Add
      `tmux-test` and `notification-test` recipes to the shared
      `just/justfile` and run the suites through them. Answered in `/g`,
      28 November 2026. Corrected while building: they already exist as
      `session-test` and `notify-relay-test`, so those were used.
- [x] **How much of the colour goes?** The colours tint the Sessions
      panel's row icons and a terminal tab's stand-in icon. - Both:
      `PROJECT_COLOURS`, `OTHER_COLOUR` and `projectColour` go, with their
      tests and the README's colour table. Answered in `/g`,
      28 November 2026.
- [x] **Where does taking the colours out go?** - Outside this plan,
      done right away in mark-house-style before `/f` runs, so Phase 2
      starts from an extension with no colours. Answered in `/g`,
      28 November 2026.
- [x] **Does Kaiku get a cspell config?** - Yes, in Phase 1, shaped like
      Juttu's. Answered in `/g`, 28 November 2026.
- [x] **How is Phase 3's boot line checked?** Killing the `kaiku`
      session to test it would end `/f`, which runs inside it. - Drop
      the check, and let the next real reboot show it. Answered in `/g`,
      28 November 2026.
- [x] **Does any phase go through a pull request?** - No: every phase
      commits straight to `main`, Kaiku included, and Kaiku's
      `CLAUDE.md` says it takes direct commits. The plan runs as
      `/f main`, which lands each phase through `/cp` in its own
      repository. Answered 28 November 2026.

## Before running /f

- [x] **Trust the Kaiku folder in Claude.** Already done, checked
      28 November 2026: `~/.claude.json` records the trust check as
      accepted for `~/github/kaiku`. The `kaiku` tmux session is
      waiting at Claude's "Do you trust this folder?" check. Run
      `tmux attach -t kaiku`, choose **Yes, I trust this folder**, then
      detach. Until then, the session cannot start after a reboot
      without somebody answering it.
- [x] **Answer the open questions above.** Done in `/g`,
      28 November 2026.
- [x] **Take the project colours out of mark-house-style.** Done
      28 November 2026: committed to mark-house-style's `main` as
      `e3bff50`, and the extension reinstalled. In
      `vscode/checkout-name/`, delete `PROJECT_COLOURS`, `OTHER_COLOUR`
      and `projectColour` from `terminals.js` and the `colour` field from
      `terminalSpec`. In `extension.js`, drop the `color` option in
      `terminalOptions` and the colour in `sessionRow`'s `ThemeIcon`.
      Remove the colour tests from `tests/terminals.test.js` and the
      colour section from `README.md`. Run `just checkout-name-test`,
      commit to `main`, and reinstall the extension. Done outside this
      plan, before `/f`, once `implement` is given.

## Phase 0: Clone and first session

- [x] Clone `bailey-medics/kaiku` into `~/github/kaiku`, beside the
      other repositories. Done 28 November 2026.
- [x] Start a tmux session called `kaiku` in that folder, running
      `claude --continue --remote-control kaiku`, falling back to a fresh
      `claude --remote-control kaiku`. This is the same command the boot
      script uses, so Remote Control shows it on the phone as `kaiku`.
      Done 28 November 2026.

## Phase 1: Kaiku's justfile, CLAUDE.md and icon

Lands in Kaiku, committed straight to `main` with `/cp`.

- [x] Add a `justfile` at the root, in the shape of Juttu's: `set shell
      := ["bash", "-c"]`, then `import? '~/.config/just/justfile'` so each
      developer's global recipes run here as plain `just <recipe>`, then
      a `default` recipe that runs `just --list`. That import is what
      makes `just stu`, `just stl`, `just cc`, `just tw` and the other
      shared recipes from mark-house-style work in Kaiku. It is optional
      (`import?`), so anybody without a global justfile is unaffected.
- [x] Add a short `CLAUDE.md` saying what Kaiku is, that it uses British
      English and sentence case, that plans live in `docs/plans/`, and a
      `## For the shared skills` section, the heading the shared skills read,
      such as `/cp`: how to run targeted tests (`just test`), and that
      a commit to `main` deploys nothing yet. It says, in these words,
      that **Kaiku takes direct commits to `main`**, because that phrase
      is what `/cp` looks for before it will commit. Keep it to
      what is true today and let it grow with the code.
- [x] Add the icon's source as `assets/kaiku.svg`, exactly this:

      ```svg
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" aria-labelledby="kaiku-title">
        <title id="kaiku-title">Kaiku</title>
        <rect width="512" height="512" fill="#12203a"/>
        <g fill="none" stroke="#5fd3c4" stroke-width="22" stroke-linecap="round">
          <path d="M256 158L196 98"/>
          <path d="M256 158L326 92"/>
        </g>
        <circle cx="196" cy="98" r="16" fill="#5fd3c4"/>
        <circle cx="326" cy="92" r="16" fill="#5fd3c4"/>
        <path fill="#5fd3c4" fill-rule="evenodd" d="M144 150H368A44 44 0 0 1 412 194V356A44 44 0 0 1 368 400H144A44 44 0 0 1 100 356V194A44 44 0 0 1 144 150ZM158 192A16 16 0 0 0 142 208V342A16 16 0 0 0 158 358H318A16 16 0 0 0 334 342V208A16 16 0 0 0 318 192Z"/>
        <circle cx="373" cy="222" r="15" fill="#12203a"/>
        <circle cx="373" cy="270" r="15" fill="#12203a"/>
        <rect x="358" y="312" width="30" height="40" rx="8" fill="#12203a"/>
        <rect x="150" y="400" width="44" height="32" rx="10" fill="#5fd3c4"/>
        <rect x="318" y="400" width="44" height="32" rx="10" fill="#5fd3c4"/>
      </svg>
      ```

      The background is solid to the edges, because the banner builder
      in mark-house-style uses an icon whole rather than setting it small
      on white.
- [x] Add `cspell.config.json` at the root, in the shape of Juttu's:
      British English (`"language": "en-GB"`) and a `words` list in
      alphabetical order, starting with `kaiku`. Any new word the later
      steps bring in goes in that list.
- [x] Add `scripts/render-icon.sh` and a `just icon` recipe that render
      `assets/kaiku.svg` to `assets/kaiku.png` at 1024 × 1024, the size
      of the other banner icons. The box has no `rsvg-convert` or
      ImageMagick, but it has Google Chrome, and a headless screenshot
      works: `google-chrome --headless=new --disable-gpu
      --hide-scrollbars --force-device-scale-factor=2
      --window-size=512,512 --screenshot=<png> file://<svg>`. The script
      refuses with a clear message when Chrome is missing, rather than
      falling back to something else. Commit the PNG alongside the SVG,
      because mark-house-style copies the PNG.
- [x] Add a bats test for `scripts/render-icon.sh` covering the missing
      Chrome message and a missing SVG, and a `just test` recipe that runs
      it. Run it and report the command and its result.

## Phase 2: Kaiku in mark-house-style

Lands in mark-house-style, committed straight to `main` in its own
checkout, `~/github/mark-house-style`, because that repository takes
direct commits. A change there applies in every repository at once. It follows
the shape of the commits that added Arnie and Digest, `e125b6e` for tmux
and `e0ec6d0` for banners. Kaiku has one checkout, so it is named like
them: Claude session `kaiku`, shell session `kaiku-tmux`, Remote Control
name `kaiku`.

- [x] In `scripts/tmux/checkout-names.sh`, add `kaiku` to the
      `arnie | digest)` case, add its row to the table in the header
      comment, and add Kaiku to `CHECKOUT_REFUSAL`. `CONTINUE_CLAUDE`
      stays true unless the open question says otherwise.
- [x] Add Kaiku to the "Run this from a ... checkout" messages in
      `scripts/tmux/claude-session.sh` and `scripts/tmux/tmux-window.sh`,
      and to their header comments.
- [x] In `scripts/tmux/titles.conf`, add `kaiku` to the
      `CLAUDE_SESSION` and `SHELL_SESSION` patterns, a `Kaiku` branch in
      `LABEL`, and `s/^kaiku/Kaiku/` in `SHELL_TITLE`, so the tabs read
      "Kaiku" and "Kaiku Tmux". Update the comment at the top to match.
- [x] In `scripts/notification/notification.sh`, add `kaiku |
      kaiku-[0-9]*` to the case that speaks the label as it is, beside
      Arnie and Digest.
- [x] Copy `assets/kaiku.png` from Kaiku to
      `scripts/notification/icons/kaiku.png`. Banners pick the icon named
      after the folder, so nothing else is needed for them.
- [x] In `vscode/checkout-name/names.js`, add `["kaiku", "Kaiku"]` to
      `SHORT_NAMES`. In `vscode/checkout-name/terminals.js`, add
      `["kaiku", "kaiku.png"]` to `PROJECT_IMAGES`. Kaiku gets no colour,
      because the project colours are being taken out.
- [x] Run `just -g checkout-name-icons` to make the tab picture in
      `vscode/checkout-name/icons/` from the new banner icon, and commit
      it.
- [x] Update `scripts/tmux/README.md` and `scripts/notification/README.md`
      where they list the projects.
- [x] Extend the tests: `scripts/tmux/tests/claude-session.bats`,
      `tmux-window.bats` and `titles.bats`,
      `scripts/notification/tests/notification.bats`, and
      `vscode/checkout-name/tests/names.test.js` and `terminals.test.js`.
- [x] Run the targeted suites from mark-house-style and report each
      command and its result. Found while building: the recipes already
      exist, in `just/session.just` and `just/banners.just`, so none were
      added. `just session-test` runs `scripts/tmux/tests`: 94 bats tests,
      all passed. `just notify-relay-test` runs the relay's tests and
      `scripts/notification/tests`: 23 Node tests and 92 bats tests, all
      passed. `just checkout-name-test`: 73 Node tests and 24 bats tests,
      all passed.
- [x] Once it is committed, reinstall the checkout-name extension the way its
      README says, so VS Code picks up the new name and icon.

## Phase 3: Kaiku's session starts at boot

This is not a change to Kaiku or mark-house-style. The dev box's boot
script, `~/.local/bin/reboot-config`, is a link into Mark's private
set-up notes. Find that checkout with
`git -C "$(dirname "$(readlink -f ~/.local/bin/reboot-config)")" rev-parse --show-toplevel`,
edit the file there, and land it with `/cp` on that checkout. Its
`CLAUDE.md` says it takes direct commits to `main`.

- [x] Add `start_session "kaiku" "${HOME}/github/kaiku"` after the
      Juttu lines, and add Kaiku to the list of sessions in the header
      comment. `quill-sessions.service` already runs the script at every
      boot, after the internet is up, so no new systemd unit is needed.
      A session that already exists is left alone, so the script is safe
      to run again by hand. A test in that repository's `box/tests` checks Kaiku starts
      last, in its checkout, carrying on its conversation:
      `bats box/tests` ran 8 tests, all passed.
- [x] ~~Check it without a reboot by killing the `kaiku` session and
      running `reboot-config`.~~ Dropped in `/g`, 28 November 2026:
      `/f` runs inside the `kaiku` session, so killing it would end the
      run. The next real reboot shows whether it works.

## Decisions

- **Kaiku starts from the shared boot script, not a service of its
  own.** Arnie and Digest each have a `*-session` service because their
  repositories ship their own session scripts. Kaiku has none, and one
  line in the shared script is the smaller change.
- **Kaiku keeps the icon's source; mark-house-style keeps a copy of the
  PNG.** The icon belongs to the project, so the SVG lives where the
  project does. mark-house-style needs the rendered PNG in its own icons
  folder, because its banner builder and tab script read only from
  there.
- **The plan runs as `/f main`.** Every phase commits straight to
  `main` in its own repository through `/cp`, with no pull requests.
  Typing `/f main` is the person's request for those commits. Phase 2
  needs Phase 1's PNG, so it comes after.
