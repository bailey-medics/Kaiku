# Kaiku

Kaiku is a new project. So far the repository holds its set-up: a
`justfile`, the project icon in `assets/`, and the script that renders
it. Plans live in `docs/plans/`.

- **British English** in prose, comments, docs and identifiers.
- **Sentence case** for titles, labels, buttons and headings.

## For the shared skills

- **Kaiku takes direct commits to `main`.** There are no branches or
  pull requests. The general rule still holds: never commit or push
  unless asked.
- **Targeted tests:** `just test` runs the bats tests in `tests/`.
- **Deploying:** a commit to `main` deploys nothing yet.
