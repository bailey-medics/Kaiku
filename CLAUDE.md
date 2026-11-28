# Kaiku

Kaiku records Turva's Friday meetings and turns spoken "Kaiku issue"
requests into GitHub issues. It is a Python package, `kaiku/`, managed
with `uv`, and the `kaiku` command. Plans live in `docs/plans/`.

- **The repository is public.** Nothing from a meeting is ever
  committed: recordings, transcripts, frames, names or the room link.
  `recordings/` and `.env` are git-ignored, and tests use made-up
  meetings.

- **British English** in prose, comments, docs and identifiers.
- **Sentence case** for titles, labels, buttons and headings.

## For the shared skills

- **Kaiku takes direct commits to `main`.** There are no branches or
  pull requests. The general rule still holds: never commit or push
  unless asked.
- **Targeted tests:** `just test` runs the Python tests with pytest,
  then the bats tests in `tests/`. `just lint` runs ruff and mypy.
- **Deploying:** a commit to `main` deploys nothing yet.
