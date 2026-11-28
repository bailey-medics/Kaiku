set shell := ["bash", "-c"]

# Each developer's own global justfile, so their personal recipes run here as
# plain `just <recipe>`. Optional: skipped for anybody who has none. It must
# set nothing, such as `shell`, which this file sets, and must not reuse a
# recipe name from this file, or just will not load.
import? '~/.config/just/justfile'


default:
    @just --list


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
