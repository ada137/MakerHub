"""Qt commands use synthetic local files and a redirected Desktop fixture."""

from collections.abc import Callable
import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.models import Theme
from makerhub.integrations.shell import WindowsShell
from makerhub.services.library import Request
from makerhub.ui import attachments
from makerhub.ui.copy_dialogs import CopyReview, CopySummary
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import FileSettings, History, ImportReview, TargetProduct
from makerhub.ui.window import MainWindow

Launch = Callable[[], MainWindow]
LEFT = Qt.MouseButton.LeftButton


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


def ready(qtbot: QtBot, ui: MainWindow) -> None:
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading or ui.jobs._callbacks), timeout=8000)


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_library_shortcut_revision_copy_and_restart(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, theme: Theme
) -> None:
    ui = launch()
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Catalog"))
    ready(qtbot, ui)
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Clamp", tags=("Tést",)))
    ui.browser.reload()
    ready(qtbot, ui)
    first, next_version = tmp_path / "factory.gcode", tmp_path / "second.gcode"
    first.write_bytes(b"first version")
    next_version.write_bytes(b"replacement")
    desktop = tmp_path / "OneDrive" / "Desktop"
    desktop.mkdir(parents=True)
    monkeypatch.setattr(WindowsShell, "desktop", lambda self: desktop)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: ([str(first)], ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(next_version), ""))
    actions = []
    copies = []

    def choose(dialog: TargetProduct) -> int:
        show(dialog)
        dialog.results.setCurrentRow(0)
        assert dialog.submit.isEnabled()
        dialog.search.setText("tÉst")
        assert not dialog.submit.isEnabled()
        dialog.refresh()
        dialog.results.setCurrentRow(0)
        qtbot.mouseClick(dialog.submit, LEFT)
        assert dialog.selected.id == product.id
        return dialog.result()

    def review(dialog: ImportReview) -> int:
        show(dialog)
        actions.append(dialog.action)
        if dialog.action == "add":
            dialog.role.setCurrentIndex(dialog.role.findData("production_ready"))
        else:
            dialog.note.setText("New offsets")
        qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    def revisions(dialog: History) -> int:
        show(dialog)
        if len(dialog.revisions) == 1:
            qtbot.mouseClick(dialog.add, LEFT)
        else:
            assert dialog.revisions[0].note == "New offsets"
            dialog.table.selectRow(1)
            assert dialog.hash.text() == dialog.revisions[1].digest.hex()
            qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    def confirm(dialog: CopyReview) -> int:
        show(dialog)
        assert dialog.plan.destination.folder == desktop
        if copies:
            assert not dialog.submit.isEnabled()
            assert dialog.action.currentData() == "skip"
            assert dialog.action.findData("overwrite") >= 0
            dialog.action.setCurrentIndex(dialog.action.findData("rename"))
        qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    def summary(dialog: CopySummary) -> int:
        show(dialog)
        copies.append(dialog.windowTitle())
        dialog.accept()
        return dialog.result()

    def detail(dialog: Detail) -> int:
        show(dialog)
        panel = dialog.files
        assert dialog.tabs.currentWidget() == panel
        assert len(panel.rows) == 1 and not panel.open.isEnabled()
        assert panel.rows[0].role == "production_ready"
        qtbot.mouseClick(panel.history, LEFT)
        assert panel.rows[0].current.number == 2
        qtbot.mouseClick(panel.history, LEFT)
        assert panel.rows[0].current.number == 1
        for _ in range(2):
            qtbot.mouseClick(panel.production, LEFT)
        assert not panel.error.isVisible()
        dialog.accept()
        return dialog.result()

    for widget, handler in ((TargetProduct, choose), (Detail, detail), (ImportReview, review),
                            (History, revisions), (CopyReview, confirm), (CopySummary, summary)):
        monkeypatch.setattr(widget, "exec", handler)
    qtbot.mouseClick(ui.browser.import_files, LEFT)
    ready(qtbot, ui)
    assert actions == ["add", "revision"] and len(copies) == 2
    for name in (first.name, "factory (2).gcode"):
        assert (desktop / "Clamp MH-000001" / name).read_bytes() == first.read_bytes() == b"first version"
    assert ui.close()
    ui = launch()
    ready(qtbot, ui)
    file, = ui.manager.catalog.files.list(product.id)
    assert file.current.number == 1
    assert len(ui.manager.catalog.files.revisions(product.id, file.id)) == 2


def test_folder_link_snapshot_changed_confirmation_and_alternate_destination(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Library"))
    ready(qtbot, ui)
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Tray"))
    folder = tmp_path / "Drawings"
    folder.mkdir()
    original = folder / "draft.txt"
    original.write_bytes(b"old")
    replacement = tmp_path / "accepted.txt"
    replacement.write_bytes(b"new")
    alternate = tmp_path / "Destination"
    alternate.mkdir()
    monkeypatch.setattr(WindowsShell, "desktop", lambda self: tmp_path / "missing")
    monkeypatch.setattr(attachments, "choose_folder",
                        lambda parent, title: str(folder if "Add" in title else alternate))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(replacement), ""))
    choices = iter((QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(choices))

    def review(dialog: ImportReview) -> int:
        show(dialog)
        if dialog.action == "add":
            dialog.mode.setCurrentIndex(1)
            assert not dialog.note.isVisible()
        qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    def settings(dialog: FileSettings) -> int:
        show(dialog)
        dialog.role.setCurrentIndex(dialog.role.findData("documentation"))
        qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    monkeypatch.setattr(ImportReview, "exec", review)
    monkeypatch.setattr(FileSettings, "exec", settings)
    monkeypatch.setattr(CopyReview, "exec", lambda dialog: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(CopySummary, "exec", lambda dialog: QDialog.DialogCode.Accepted)
    dialog = Detail(ui, catalog, ui.jobs, product)
    show(dialog)
    panel = dialog.files
    dialog.tabs.setCurrentWidget(panel)
    qtbot.mouseClick(panel.folder, LEFT)
    assert panel.rows[0].path == original and panel.snapshot.isEnabled()
    original.rename(tmp_path / "moved.txt")
    qtbot.mouseClick(panel.check, LEFT)
    assert panel.table.item(0, 4).text() == "Missing"
    assert not panel.snapshot.isEnabled()
    qtbot.mouseClick(panel.relink, LEFT)
    assert panel.rows[0].path == original
    qtbot.mouseClick(panel.relink, LEFT)
    assert panel.rows[0].path == replacement
    qtbot.mouseClick(panel.details, LEFT)
    assert panel.rows[0].role == "documentation"
    qtbot.mouseClick(panel.snapshot, LEFT)
    assert len(panel.rows) == 2
    assert panel.history.isEnabled() and panel.open.isEnabled()
    qtbot.mouseClick(panel.copy, LEFT)
    assert (alternate / "accepted.txt").read_bytes() == b"new"
    assert not panel.error.isVisible()
    dialog.accept()

def test_copy_review_keeps_each_choice_and_confirms_each_overwrite_after_restart(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Catalog"))
    ready(qtbot, ui)
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Clamp"))
    sources = [tmp_path / "left.step", tmp_path / "right.step"]
    for source in sources:
        source.write_bytes(b"first")
    files = catalog.files.import_files(product.id, catalog.files.review(sources).accepted,
                                       role="production_ready")
    dest = tmp_path / "Copies"
    dest.mkdir()
    initial = catalog.files.exports.plan(product, dest, production=True)
    assert all(r.state == "Copied" for r in catalog.files.exports.copy(initial))
    for file in files:
        source = tmp_path / file.name
        source.write_bytes(b"second")
        catalog.files.import_files(product.id, catalog.files.review([source]).accepted, revision_of=file.id)
    assert ui.close()
    ui = launch()
    ready(qtbot, ui)
    exports = ui.manager.catalog.files.exports
    plan = exports.plan(product, dest, production=True)
    dialog = CopyReview(ui, plan)
    show(dialog)
    assert not dialog.submit.isEnabled()
    for i, item in enumerate(plan.items):
        dialog.table.selectRow(i)
        assert dialog.action.currentData() == "skip"
        dialog.action.setCurrentIndex(dialog.action.findData("overwrite"))
        assert dialog.choices[item.asset.id] == "overwrite"
    questions: list[str] = []
    answers = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes])

    def confirm(parent: QDialog, title: str, message: str, *args: object) -> QMessageBox.StandardButton:
        questions.append(message)
        return next(answers)

    monkeypatch.setattr(QMessageBox, "question", confirm)
    qtbot.mouseClick(dialog.submit, LEFT)
    assert dialog.isVisible() and len(questions) == 2
    assert all((dialog.target / f.name).read_bytes() == b"first" for f in files)
    qtbot.mouseClick(dialog.submit, LEFT)
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert len(questions) == 4 and all(str(dialog.target / f.name) in q for f, q in zip(files, questions))
    assert all(r.state == "Copied" for r in exports.copy(plan, dialog.choices))
    assert all((dialog.target / f.name).read_bytes() == b"second" for f in files)
