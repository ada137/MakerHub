from collections.abc import Callable, Iterator
import os
from pathlib import Path
import socket

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from makerhub.app import build_window
from makerhub.integrations.windows import LocalFolders
from makerhub.services.library import LibraryManager
from makerhub.services.catalog import Catalog
from makerhub.storage.database import Schema
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Events
from makerhub.ui.window import MainWindow


@pytest.fixture
def store(tmp_path: Path) -> LibraryStore:
    profile = tmp_path / "profile"
    profile.mkdir(exist_ok=True)
    return LibraryStore(LocalFolders((tmp_path / "excluded",)), Schema(), lambda: 123_000, profile=profile)


@pytest.fixture
def catalog(store: LibraryStore, tmp_path: Path) -> Iterator[Catalog]:
    session = store.acquire(tmp_path, name="Catalog")
    try:
        yield session.catalog
    finally:
        session.close()


@pytest.fixture
def manager(store: LibraryStore, tmp_path: Path) -> Iterator[LibraryManager]:
    events = Events(tmp_path / "profile")
    manager = LibraryManager(store, events)
    try:
        yield manager
    finally:
        manager.close()
        events.close()


@pytest.fixture
def launch(qapp: QApplication, qtbot: QtBot, tmp_path: Path,
           monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[], MainWindow]]:
    home = tmp_path / "profile"
    events = Events(home)
    windows: list[MainWindow] = []

    def offline(*args: object) -> None:
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "unused"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "unused"))

    def start() -> MainWindow:
        ui = build_window(qapp, home, events)
        windows.append(ui)
        if os.environ.get("MAKERHUB_DESKTOP_TEST") == "1":
            assert qapp.platformName() == "windows"
            with qtbot.waitExposed(ui, timeout=8000):
                ui.show()
        else:
            ui.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            ui.show()
        qtbot.waitUntil(lambda: not ui.busy, timeout=8000)
        return ui

    yield start
    for ui in windows:
        ui.close()
        ui.shutdown()
        ui.deleteLater()
    events.close()
    assert not (tmp_path / "unused" / "MakerHub").exists()
