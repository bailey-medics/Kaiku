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
