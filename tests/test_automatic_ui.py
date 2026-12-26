"""Exercise the actual timer and backup controls without touching a real user profile."""

from collections.abc import Callable
from datetime import datetime, timedelta
import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTime
from PySide6.QtWidgets import QApplication, QDialog
from pytestqt.qtbot import QtBot

from makerhub.domain.models import Theme
from makerhub.domain.schedules import Issue, Policy
from makerhub.services.library import Request
from makerhub.ui import automatic
from makerhub.ui.automatic import ScheduleDialog
from makerhub.ui.window import MainWindow


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_automatic_workflow(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                            monkeypatch: pytest.MonkeyPatch, theme: Theme) -> None:
    ui = launch()
    ui.resize(900, 600)
    ui._select_theme(theme)
    ui.settings_nav.click()
    assert not ui.automatic.isVisible()
    ui.activate(Request(tmp_path, "Workshop"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    ui.settings_nav.click()
    panel = ui.automatic
    assert panel.isVisible() and panel.mode.text() == "Off" and not panel.timer.isActive()
    assert not panel.state and not panel.run.isVisible()
    now = datetime.now().astimezone().replace(hour=9, minute=0, second=0, microsecond=0)
    panel.service.clock = lambda: now
    parent = tmp_path / "Private copies"
    parent.mkdir()
    monkeypatch.setattr(automatic, "choose_folder", lambda *args: str(parent))

    def configure(dialog: ScheduleDialog) -> int:
        show(dialog)
        assert not dialog.submit.isEnabled()
        assert dialog.daily.time() == QTime(18, 0) and dialog.keep.value() == 7
        dialog.choose.click()
        assert dialog.target and not dialog.target.folder.exists()
        assert dialog.path.toPlainText() == str(dialog.target.folder)
        dialog.daily.setTime(QTime(9, 1))
        dialog.keep.setValue(2)
        assert "newest 2" in dialog.retention.text() and dialog.submit.isEnabled()
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(ScheduleDialog, "exec", lambda dialog: QDialog.DialogCode.Rejected)
    panel.edit.click()
    assert not panel.state and not list(parent.iterdir())
    monkeypatch.setattr(ScheduleDialog, "exec", configure)
    panel.edit.click()
    assert panel.state is not None, ui.backup_notice.text()
    assert panel.timer.isActive() and "09:01" in panel.detail.text() and "Keep 2" in panel.detail.text()
    folder = panel.state.target.folder
    assert not list(folder.glob("*.mhbackup")) and not ui.backup_alert.isVisible()
    ui.library_nav.click()
    now += timedelta(minutes=1)
    barrier = QDialog(ui)
    barrier.setModal(True)
    show(barrier)
    panel.check()
    assert panel.state.verified is None and panel.timer.isActive()
    barrier.reject()
    panel.timer.start(1)
    qtbot.waitUntil(lambda: panel.state.verified is not None, timeout=8000)
    assert panel.state.verified == now and len(panel.state.copies) == 1
    assert not ui.backup_alert.isVisible() and ui.browser.isVisible()
    # Stand in for a sleeping PC and a drive disconnected at wake.
    missing = folder.rename(parent / "unplugged")
    now += timedelta(days=5)
    panel.timer.start(1)
    qtbot.waitUntil(lambda: ui.backup_alert.isVisible(), timeout=8000)
    assert panel.state.issue == Issue.DESTINATION and "folder" in ui.backup_notice.text()
    ui.review_backups.click()
    qtbot.waitUntil(lambda: panel.isVisible())
    assert panel.run.text() == "Retry now" and "Never" not in panel.history.text()
    missing.rename(folder)
    panel.run.click()
    assert len(panel.state.copies) == 2 and panel.state.verified == now
    assert not ui.backup_alert.isVisible()
    panel.pause.click()
    assert not panel.state.enabled and not panel.timer.isActive()
    assert len(list(folder.glob("*.mhbackup"))) == 2
    ui.activate(Request(tmp_path, "Another"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    ui.settings_nav.click()
    assert panel.state is None and not panel.timer.isActive() and not ui.backup_alert.isVisible()


def test_startup_catchup_and_issue_persistence(launch: Callable[[], MainWindow], tmp_path: Path,
                                              qtbot: QtBot) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Restart"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    service = ui.automatic.service
    service.clock = lambda: datetime.now().astimezone() - timedelta(days=4)
    ui.jobs.call(ui, lambda: service.configure(service.select(tmp_path), Policy(), None))
    ui.close()
    ui = launch()
    panel = ui.automatic
    qtbot.waitUntil(lambda: bool(panel.state and panel.state.verified), timeout=8000)
    first = panel.state
    assert len(first.copies) == 1
    panel.check()
    assert panel.state == first
    ui.settings_nav.click()
    first.target.folder.rename(tmp_path / "disconnected")
    panel.run.click()
    assert panel.state.issue == Issue.DESTINATION
    ui.close()
    ui = launch()
    qtbot.waitUntil(lambda: ui.backup_alert.isVisible())
    assert ui.automatic.state.issue == Issue.DESTINATION
    assert ui.automatic.state.verified == first.verified
    ui.review_backups.click()
    ui.automatic.pause.click()
    assert not ui.automatic.timer.isActive() and not ui.backup_alert.isVisible()
