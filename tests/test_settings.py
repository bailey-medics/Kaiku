"""Tests for kaiku.settings."""

from pathlib import Path

import pytest

from kaiku.settings import DEFAULTS, SettingsError, load_settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def test_with_no_file_the_defaults_are_used(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / ".env")

    assert settings.issue_repo == "turva-uk/turva"
    assert settings.turva_path == Path("~/github/turva").expanduser()
    assert settings.whisper_model == "small.en"
    assert settings.whisper_beam_size == 5
    assert settings.keep_days == 90
    assert settings.room_link == ""


def test_the_file_overrides_the_defaults(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_WHISPER_MODEL=medium.en\nKAIKU_KEEP_DAYS=30\n", encoding="utf-8")

    settings = load_settings(env)

    assert settings.whisper_model == "medium.en"
    assert settings.keep_days == 30


def test_the_environment_overrides_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_WHISPER_MODEL=medium.en\n", encoding="utf-8")
    monkeypatch.setenv("KAIKU_WHISPER_MODEL", "tiny.en")

    assert load_settings(env).whisper_model == "tiny.en"


@pytest.mark.parametrize("value", ["five", "0", "-3"])
def test_a_bad_number_is_refused_by_name(tmp_path: Path, value: str) -> None:
    env = tmp_path / ".env"
    env.write_text(f"KAIKU_KEEP_DAYS={value}\n", encoding="utf-8")

    with pytest.raises(SettingsError, match="KAIKU_KEEP_DAYS"):
        load_settings(env)


def test_an_issue_repo_without_an_owner_is_refused(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_ISSUE_REPO=turva\n", encoding="utf-8")

    with pytest.raises(SettingsError, match="KAIKU_ISSUE_REPO must be owner/name"):
        load_settings(env)


def test_an_empty_setting_is_refused_by_name(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_WHISPER_MODEL=\n", encoding="utf-8")

    with pytest.raises(SettingsError, match="KAIKU_WHISPER_MODEL is empty"):
        load_settings(env)


def test_the_room_link_is_required_only_when_asked_for(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / ".env")

    with pytest.raises(SettingsError, match="KAIKU_ROOM_LINK is not set"):
        settings.require_room_link()


def test_the_example_file_loads(tmp_path: Path) -> None:
    example = Path(__file__).resolve().parent.parent / ".env.example"

    assert load_settings(example).issue_repo == "turva-uk/turva"
