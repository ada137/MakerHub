from collections.abc import Callable
import os
from pathlib import Path
from uuid import uuid4

import pytest
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QDialog
from pytestqt.qtbot import QtBot

from makerhub.domain.models import Location, Preferences, Problem, Theme
from makerhub.services.library import Request
from makerhub.storage.profile import Profile
from makerhub.ui import window
from makerhub.ui.theme import contrast
from makerhub.ui.widgets import CreateDialog
from makerhub.ui.window import MainWindow

Launch = Callable[[], MainWindow]
LEFT = Qt.MouseButton.LeftButton


def test_create_restart_switch_and_exit(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    assert ui.pages.currentWidget() == ui.chooser
    assert ui.chooser.create.accessibleName() == "Create library"
    assert ui.chooser.themes.options[Theme.SYSTEM].isChecked()
    ui.resize(900, 600)

    def complete(dialog: CreateDialog) -> int:
        if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
            dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.name.setText("Dílna #1")
        dialog.folder.setText(str(tmp_path))
        assert dialog.submit.isEnabled()
        QTimer.singleShot(0, dialog.submit.click)
        return QDialog.exec(dialog)

    monkeypatch.setattr(CreateDialog, "exec", complete)
    qtbot.keyClick(ui.chooser.create, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current
    first = ui.current.location
    assert first.root == tmp_path / "Dílna #1"
    assert ui.details.identity.text() == str(first.library_id)
    assert ui.surface.currentWidget() == ui.browser
    assert ui.close()
    ui = launch()
    assert ui.current and ui.current.location == first
    assert (ui.width(), ui.height()) == (900, 600)
    qtbot.mouseClick(ui.details_nav, LEFT)
    assert ui.pages.currentWidget() == ui.details
    qtbot.mouseClick(ui.details.switch, LEFT)
    assert ui.chooser.cancel.isVisible()
    qtbot.mouseClick(ui.chooser.cancel, LEFT)
    assert ui.surface.currentWidget() == ui.browser
    ui.activate(Request(tmp_path, "Other"))
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current and ui.current.location != first
    qtbot.mouseClick(ui.details_nav, LEFT)
    qtbot.mouseClick(ui.details.switch, LEFT)
    monkeypatch.setattr(window, "choose_folder", lambda *args: str(first.root))
    qtbot.mouseClick(ui.chooser.open, LEFT)
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current and ui.current.location == first
    assert ui.close()


def test_themes_and_keyboard(launch: Launch, qtbot: QtBot, qapp: QApplication) -> None:
    ui = launch()
    qtbot.keyClick(ui.settings_nav, Qt.Key.Key_Space)
    assert ui.pages.currentWidget() == ui.settings
    for theme in (Theme.LIGHT, Theme.DARK, Theme.SYSTEM):
        qtbot.mouseClick(ui.settings.themes.options[theme], LEFT)
        assert ui.chooser.themes.options[theme].isChecked()
        palette = qapp.palette()
        bg = palette.color(QPalette.ColorRole.Window)
        assert contrast(bg, palette.color(QPalette.ColorRole.WindowText)) >= 4.5
        assert contrast(bg, palette.color(QPalette.ColorRole.Accent)) >= 4.5
        if theme is not Theme.SYSTEM:
            assert (bg.lightness() < 128) == (theme == Theme.DARK)
        else:
            assert (bg.lightness() < 128) == (qapp.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        ui.close()
        ui = launch()
        assert ui.prefs.theme == theme
        assert ui.chooser.themes.options[theme].isChecked()
        qtbot.mouseClick(ui.settings_nav, LEFT)
    qtbot.mouseClick(ui.library_nav, LEFT)
    assert ui.pages.currentWidget() == ui.chooser


def test_failed_switch_stays_open(launch: Launch, qtbot: QtBot, tmp_path: Path) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "My Library"))
    assert not ui.close()
    qtbot.waitUntil(lambda: not ui.busy)
    first = ui.current
    assert first
    ui.activate(Request(tmp_path / "missing"))
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current == first
    assert ui.message.text() == Problem.MISSING.value
    assert ui.chooser.cancel.isVisible()
    assert Profile(tmp_path / "profile").load().last == first.location


def test_missing_startup_location(launch: Launch, tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    prefs = Preferences(last=Location(missing, uuid4()), bounds=(80_000, 40_000, 900, 700))
    assert Profile(tmp_path / "profile").save(prefs)
    ui = launch()
    assert not missing.exists()
    assert ui.message.text() == Problem.MISSING.value
    assert ui.pages.currentWidget() == ui.chooser
    assert ui.screen().availableGeometry().intersects(ui.geometry())


def test_long_path_in_small_window(launch: Launch, tmp_path: Path, qtbot: QtBot) -> None:
    ui = launch()
    ui.resize(720, 480)
    ui.activate(Request(tmp_path, "Long" * 24))
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current
    qtbot.mouseClick(ui.details_nav, LEFT)
    assert ui.details.path.text() == str(ui.current.location.root)
    for widget in (ui.details.title, ui.details.path, ui.details.identity, ui.details.switch):
        assert widget.mapTo(ui, QPoint(widget.width(), 0)).x() <= ui.width()
