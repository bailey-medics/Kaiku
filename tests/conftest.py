"""Keeps every test away from real worktrees, banners and build records."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def no_real_builds(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing: Path = tmp_path_factory.mktemp("no-scripts")

    for name in ("WORKTREES", "NEW_WORKTREE", "START_BUILD", "NOTIFICATION"):
        monkeypatch.setattr(f"kaiku.build.{name}", missing / name.lower())
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("state")))
