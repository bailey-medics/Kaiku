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
- **Pre-commit and CI:** `just hooks` switches on the git hook, which
  runs `.pre-commit-config.yaml` on each commit, and `just pc` runs it
  over every file. CI, `.github/workflows/ci.yml`, runs the same hooks
  and both test suites on every push to `main`. A real failure there is
  fixed with a new commit, never by force pushing.
- **Deploying:** a commit to `main` deploys nothing yet.
