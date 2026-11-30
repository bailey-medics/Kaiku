"""Tests for kaiku.turva_code, with a made-up repository and its remote."""

import json
import subprocess
from pathlib import Path

import pytest

from kaiku.cli import main
from kaiku.settings import DEFAULTS
from kaiku.turva_code import TurvaError, fetch, list_files, search, show


def git(folder: Path, *args: str) -> None:
    identity = ["-c", "user.name=Ana", "-c", "user.email=ana@example.com"]
    subprocess.run(["git", "-C", str(folder), *identity, *args], check=True, capture_output=True)


def commit(folder: Path, path: str, text: str) -> None:
    (folder / path).parent.mkdir(parents=True, exist_ok=True)
    (folder / path).write_text(text, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-m", "A change")


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    folder = tmp_path / "remote"
    folder.mkdir()
    git(folder, "init", "-b", "main")
    commit(folder, "src/Button.tsx", "export const Button = 1\n-Opager\n")

    return folder


@pytest.fixture
def checkout(remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clone on another branch, whose own files differ from main's."""
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)

    folder = tmp_path / "turva"
    git(tmp_path, "clone", str(remote), str(folder))
    git(folder, "switch", "-c", "other")
    commit(folder, "src/Unfinished.tsx", "export const Unfinished = 1\n")
    monkeypatch.setenv("KAIKU_TURVA_PATH", str(folder))

    return folder


def test_only_main_is_read_whatever_branch_is_checked_out(checkout: Path) -> None:
    assert list_files(checkout) == "src/Button.tsx\n"
    assert search(checkout, "Unfinished") == ""
    assert search(checkout, "const Button") == (
        "origin/main:src/Button.tsx:1:export const Button = 1\n"
    )
    assert show(checkout, "src/Button.tsx").startswith("export const Button")


def test_a_fetch_brings_mains_new_commits(checkout: Path, remote: Path) -> None:
    commit(remote, "src/New.tsx", "new\n")
    assert "New" not in list_files(checkout)

    fetch(checkout)

    assert "src/New.tsx" in list_files(checkout)


def test_text_that_looks_like_an_option_is_only_searched_for(checkout: Path) -> None:
    ran = checkout.parent / "ran"

    assert search(checkout, "-Opager") == "origin/main:src/Button.tsx:2:-Opager\n"
    assert search(checkout, f"--open-files-in-pager=touch {ran}") == ""
    assert not ran.exists()


def test_a_path_that_looks_like_an_option_or_another_commit_is_refused(checkout: Path) -> None:
    out = checkout.parent / "out"

    for path in (f"--output={out}", "../remote/src/Button.tsx", "other:src/Unfinished.tsx", ""):
        with pytest.raises(TurvaError):
            show(checkout, path)

    assert not out.exists()


def test_a_folder_that_is_not_a_checkout_is_reported(tmp_path: Path) -> None:
    for read in (fetch, list_files):
        with pytest.raises(TurvaError, match="git could not"):
            read(tmp_path)


def test_the_command_prints_what_it_finds_in_the_checkout_in_the_settings(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["turva", "fetch"]) == 0
    assert main(["turva", "list"]) == 0
    assert main(["turva", "show", "src/Button.tsx"]) == 0
    assert main(["turva", "search", "const Button"]) == 0
    assert main(["turva", "search", "nowhere"]) == 0

    printed = capsys.readouterr().out
    assert "src/Button.tsx\nexport const Button = 1" in printed
    assert printed.endswith("Nothing was found.\n")


def test_the_command_takes_no_git_options(checkout: Path) -> None:
    for command in (
        ["fetch", "--upload-pack=touch"],
        ["list", "--output=x"],
        ["show", "--output=x"],
        ["search", "-Otouch", "Button"],
        ["push"],
    ):
        with pytest.raises(SystemExit):
            main(["turva", *command])


def test_claude_may_run_only_the_limited_command_on_turva() -> None:
    path = Path(__file__).parent.parent / ".claude" / "settings.json"
    allowed = json.loads(path.read_text(encoding="utf-8"))["permissions"]["allow"]

    assert [rule for rule in allowed if "git" in rule.split("(")[-1].split()[0]] == []
    assert [rule for rule in allowed if "turva" in rule] == [
        "Bash(uv run kaiku turva fetch)",
        "Bash(uv run kaiku turva list)",
        "Bash(uv run kaiku turva search *)",
        "Bash(uv run kaiku turva show *)",
    ]
