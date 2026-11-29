set shell := ["bash", "-c"]

# Each developer's own global justfile, so their personal recipes run here as
# plain `just <recipe>`. Optional: skipped for anybody who has none. It must
# set nothing, such as `shell`, which this file sets, and must not reuse a
# recipe name from this file, or just will not load.
import? '~/.config/just/justfile'


default:
    @just --list


# Fail if any call is running, since they share one room and one Claude session
_no-call:
    @./scripts/dev-call.sh free


# Render assets/kaiku.svg to assets/kaiku.png, at 1024 x 1024
icon:
    @./scripts/render-icon.sh


# Run the tests: the Python suite, then the bats tests for the scripts
test:
    uv run pytest
    bats tests


# Check the Python: lint, formatting and types
lint:
    uv run ruff check
    uv run ruff format --check
    uv run mypy


# The path is relative, so git resolves it against whichever worktree is
# committing and each runs its own branch's hook. Not `pre-commit install`:
# it refuses to run while core.hooksPath is set.
# Switch on the git hook, which runs the pre-commit checks on every commit
hooks:
    git config core.hooksPath .githooks


alias pc := pre-commit
# Run every pre-commit check over every file, as CI does
pre-commit:
    pre-commit run --all-files


# Install and switch on the Friday timer, which makes the dev box join the call itself
timer-install:
    mkdir -p ~/.config/systemd/user
    cp systemd/kaiku-join.service systemd/kaiku-join.timer ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now kaiku-join.timer
    systemctl --user list-timers kaiku-join.timer


# Switch off and remove the Friday timer
timer-remove:
    -systemctl --user disable --now kaiku-join.timer
    rm -f ~/.config/systemd/user/kaiku-join.service ~/.config/systemd/user/kaiku-join.timer
    systemctl --user daemon-reload


# Claude runs this when asked to in the kaiku session. In the foreground it
# would wait on that same session, which the meeting is handed to at the end.
# Start recording a business meeting in the background, and return at once
business: _no-call
    systemd-run --user --unit kaiku-business --collect --working-directory="{{justfile_directory()}}" --setenv=PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" "$HOME/.local/bin/uv" run kaiku join --purpose business
    @echo "Recording the business meeting. 'just business-stop' ends it early; 'journalctl --user -u kaiku-business' shows its progress."


# End the business meeting being recorded, as if everyone had left
business-stop:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! systemctl --user is-active --quiet kaiku-business; then
        echo "No business meeting is being recorded."
        exit 1
    fi
    folder="$(grep -l '"purpose": "business"' recordings/*/meeting.json 2>/dev/null | sort | tail -1 | xargs -r dirname)"
    if [[ -z "${folder}" ]]; then
        echo "No business meeting is being recorded."
        exit 1
    fi
    touch "${folder}/STOP"
    echo "Asked the business meeting in ${folder} to stop."


# Claude runs these two when asked to in the kaiku session, as CLAUDE.md says.
# Start a dev call in the background; `--live` opens issues during it, `--dry-run` only drafts them
dev *FLAGS:
    @./scripts/dev-call.sh start {{FLAGS}}


# End the dev call being recorded, as if everyone had left
dev-stop:
    @./scripts/dev-call.sh stop
