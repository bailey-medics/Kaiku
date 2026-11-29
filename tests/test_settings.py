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


def test_the_mode_and_live_settings_have_defaults(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / ".env")

    assert settings.mode == "after"
    assert settings.live_whisper_model == "base.en"
    assert settings.live_chunk_seconds == 30
    assert settings.live_overlap_seconds == 10
    assert settings.live_quiet_seconds == 15
    assert settings.live_wait_seconds == 90


@pytest.mark.parametrize("mode", ["after", "live"])
def test_each_mode_is_read(tmp_path: Path, mode: str) -> None:
    env = tmp_path / ".env"
    env.write_text(f"KAIKU_MODE={mode}\n", encoding="utf-8")

    assert load_settings(env).mode == mode


def test_a_bad_mode_is_refused_naming_both(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_MODE=sometimes\n", encoding="utf-8")

    with pytest.raises(SettingsError, match="KAIKU_MODE must be after or live, not 'sometimes'"):
        load_settings(env)


@pytest.mark.parametrize(
    "name",
    [
        "KAIKU_LIVE_CHUNK_SECONDS",
        "KAIKU_LIVE_OVERLAP_SECONDS",
        "KAIKU_LIVE_QUIET_SECONDS",
        "KAIKU_LIVE_WAIT_SECONDS",
    ],
)
def test_a_bad_live_number_is_refused_by_name(tmp_path: Path, name: str) -> None:
    env = tmp_path / ".env"
    env.write_text(f"{name}=0\n", encoding="utf-8")

    with pytest.raises(SettingsError, match=name):
        load_settings(env)


def test_the_github_token_is_read_and_kept_out_of_the_repr(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_GITHUB_TOKEN= made-up-token \n", encoding="utf-8")

    settings = load_settings(env)

    assert settings.github_token == "made-up-token"
    assert "made-up-token" not in repr(settings)


def test_the_github_token_is_empty_by_default(tmp_path: Path) -> None:
    assert load_settings(tmp_path / ".env").github_token == ""


def test_gh_is_the_one_on_path_by_default(tmp_path: Path) -> None:
    assert load_settings(tmp_path / ".env").gh == "gh"


def test_gh_can_name_the_real_gh(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("KAIKU_GH=~/bin/gh\n", encoding="utf-8")

    assert load_settings(env).gh == str(Path.home() / "bin" / "gh")


def test_nobody_may_start_a_story_by_default(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "none").builders == ()


def test_the_builders_are_split_at_commas_and_kept_whole(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text('KAIKU_BUILDERS=" Ana Lee, Bo ,, "\n', encoding="utf-8")

    assert load_settings(env).builders == ("Ana Lee", "Bo")


def test_the_build_repositories_file_is_optional(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    assert load_settings(env).build_repos is None

    env.write_text("KAIKU_BUILD_REPOS=~/repos.json\n", encoding="utf-8")
    assert load_settings(env).build_repos == Path.home() / "repos.json"
