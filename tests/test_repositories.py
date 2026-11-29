"""Tests for kaiku.repositories."""

import json
from pathlib import Path
from typing import Any

import pytest

from kaiku.repositories import Repositories, load_repositories
from kaiku.settings import SettingsError, load_settings


def load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: Any) -> Repositories:
    path = tmp_path / "repos.json"
    path.write_text(entries if isinstance(entries, str) else json.dumps(entries), encoding="utf-8")
    monkeypatch.setenv("KAIKU_BUILD_REPOS", str(path))

    return load_repositories(load_settings(tmp_path / "none"))


def test_without_a_file_only_turva_is_approved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_TURVA_PATH", "/made/up/turva")
    monkeypatch.delenv("KAIKU_BUILD_REPOS", raising=False)

    found = load_repositories(load_settings(tmp_path / "none"))

    assert found.checkouts == {"turva": Path("/made/up/turva")}
    assert found.spoken == {("turva",): "turva"}


def test_the_file_adds_repositories_and_mishearings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_TURVA_PATH", "/made/up/turva")
    entry = {"name": "other-app", "checkout": "~/other", "heard": ["Udder app", "Other-Apps."]}

    found = load(tmp_path, monkeypatch, [entry])

    assert found.checkouts == {
        "turva": Path("/made/up/turva"),
        "other-app": Path.home() / "other",
    }
    assert found.spoken == {
        ("turva",): "turva",
        ("other", "app"): "other-app",
        ("udder", "app"): "other-app",
        ("other", "apps"): "other-app",
    }


def test_the_file_may_give_turvas_checkout_and_mishearings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {"name": "turva", "checkout": "/elsewhere/turva", "heard": ["turver"]}

    found = load(tmp_path, monkeypatch, [entry])

    assert found.checkouts == {"turva": Path("/elsewhere/turva")}
    assert found.spoken == {("turva",): "turva", ("turver",): "turva"}


GOOD = {"name": "app", "checkout": "/app"}


@pytest.mark.parametrize(
    ("entries", "problem"),
    [
        ("{", "could not be read"),
        ({}, "must hold a list"),
        (["app"], "must hold a list"),
        ([{"checkout": "/app"}], "lower-case words"),
        ([{**GOOD, "name": "App"}], "lower-case words"),
        ([{**GOOD, "name": "../app"}], "lower-case words"),
        ([GOOD, GOOD], "listed twice"),
        ([{"name": "app"}], "full path"),
        ([{**GOOD, "checkout": "app"}], "full path"),
        ([{**GOOD, "heard": "ap"}], "must be a list"),
        ([{**GOOD, "heard": ["12"]}], "no words"),
        ([{**GOOD, "heard": ["Turva"]}], "listed for both turva and app"),
    ],
)
def test_a_file_with_anything_wrong_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: Any, problem: str
) -> None:
    with pytest.raises(SettingsError, match=problem):
        load(tmp_path, monkeypatch, entries)


def test_a_file_that_is_missing_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KAIKU_BUILD_REPOS", str(tmp_path / "gone.json"))

    with pytest.raises(SettingsError, match=r"gone\.json could not be read"):
        load_repositories(load_settings(tmp_path / "none"))
