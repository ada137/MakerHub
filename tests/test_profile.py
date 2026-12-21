from pathlib import Path
from uuid import uuid4

import pytest

from makerhub.domain.models import Location, Preferences, Theme
from makerhub.storage.profile import Events, Profile


def test_persistence(tmp_path: Path) -> None:
    prefs = Preferences(Theme.DARK, Location(tmp_path / "Dílna", uuid4()), (-50, 20, 960, 600), True)
    assert Profile(tmp_path).save(prefs)
    assert Profile(tmp_path).load() == prefs


def test_bad_fields_ignored(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text(
        '{"version": 1, "theme": {}, "bounds": [2,3,4], "last": "bad"}'
    )
    assert Profile(tmp_path).load() == Preferences()


def test_preserve_invalid_and_newer_settings(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("invalid")
    profile = Profile(tmp_path)
    assert profile.load() == Preferences()
    assert profile.warning
    assert profile.save(Preferences(Theme.LIGHT))
    assert next(tmp_path.glob("*.invalid")).read_text() == "invalid"
    path.write_text('{"version": 2}')
    profile = Profile(tmp_path)
    assert profile.load() == Preferences()
    assert not profile.save(Preferences())
    assert path.read_text() == '{"version": 2}'


def test_failed_replace_preserves_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = Profile(tmp_path)
    assert profile.save(Preferences(Theme.DARK))

    def deny(*args: object) -> None:
        raise PermissionError

    monkeypatch.setattr(Path, "replace", deny)
    assert not profile.save(Preferences(Theme.LIGHT))
    assert profile.warning
    assert Profile(tmp_path).load().theme is Theme.DARK
    assert not list(tmp_path.glob(".makerhub-*"))


def test_unavailable_profile(tmp_path: Path) -> None:
    file = tmp_path / "blocked"
    file.touch()
    profile = Profile(file)
    assert profile.load() == Preferences()
    assert not profile.save(Preferences())
    events = Events(file)
    assert not events.available
    events.close()
